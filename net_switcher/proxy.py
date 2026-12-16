"""Local multi-interface load-balancing HTTP/HTTPS and SOCKS5 proxy.

Runs in a dedicated background asyncio thread so it integrates cleanly with
tkinter/customtkinter GUIs and CLI tools with zero third-party dependencies.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
import struct
import threading
import time

from .traffic import client_name, host_rule
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit


@dataclass
class LinkEndpoint:
    key: str  # "ethernet" | "wifi"
    name: str
    ipv4: str
    healthy: bool = True


@dataclass
class LinkStats:
    active_connections: int = 0
    total_connections: int = 0
    bytes_sent: int = 0
    bytes_recv: int = 0
    errors: int = 0


class LinkSelector:
    """Chooses which outbound interface should handle a new connection."""

    def __init__(self, policy: str = "sticky_host", ethernet_weight: int = 50) -> None:
        self._lock = threading.Lock()
        self.policy = policy
        self.ethernet_weight = max(0, min(100, int(ethernet_weight)))
        self._links: Dict[str, LinkEndpoint] = {}
        self._rr_counter = 0
        self._weighted_bucket = 0
        self.blocked = set()

    def update_links(self, links: Dict[str, LinkEndpoint]) -> None:
        with self._lock:
            self._links = dict(links)

    def update_policy(self, policy: str, ethernet_weight: int) -> None:
        with self._lock:
            self.policy = policy
            self.ethernet_weight = max(0, min(100, int(ethernet_weight)))

    def set_health(self, key: str, healthy: bool) -> None:
        with self._lock:
            if key in self._links:
                self._links[key].healthy = healthy

    def block(self, keys):
        with self._lock:
            self.blocked = set(keys)

    def get_link(self, key: str) -> Optional[LinkEndpoint]:
        with self._lock:
            return self._links.get(key)

    def available_links(self) -> List[LinkEndpoint]:
        with self._lock:
            healthy = [ep for ep in self._links.values() if ep.healthy and ep.ipv4 and ep.key not in self.blocked]
            if healthy:
                return healthy
            return [ep for ep in self._links.values() if ep.ipv4 and ep.key not in self.blocked]

    def choose(self, target_host: str, pinned_key: Optional[str] = None) -> List[LinkEndpoint]:
        """Return ordered candidate endpoints (primary first, optional fallback second)."""
        with self._lock:
            if pinned_key is not None:
                ep = self._links.get(pinned_key)
                return [ep] if (ep and ep.ipv4 and ep.key not in self.blocked) else []

            healthy = [ep for ep in self._links.values() if ep.healthy and ep.ipv4 and ep.key not in self.blocked]
            pool = healthy if healthy else [ep for ep in self._links.values() if ep.ipv4 and ep.key not in self.blocked]
            if not pool:
                return []
            if len(pool) == 1:
                return list(pool)

            eth = next((ep for ep in pool if ep.key == "ethernet"), pool[0])
            wifi = next((ep for ep in pool if ep.key == "wifi"), pool[-1])

            if self.policy != "round_robin" and self.ethernet_weight >= 100:
                return [eth, wifi]
            if self.policy != "round_robin" and self.ethernet_weight <= 0:
                return [wifi, eth]

            if self.policy == "sticky_host":
                digest = hashlib.sha256(target_host.lower().encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:2], "big") % 100
                primary, fallback = (eth, wifi) if bucket < self.ethernet_weight else (wifi, eth)
                return [primary, fallback]

            if self.policy in ("weighted", "adaptive"):
                # Smooth deterministic weighted distribution (Bresenham-style accumulator)
                self._weighted_bucket += self.ethernet_weight
                if self._weighted_bucket >= 100:
                    self._weighted_bucket -= 100
                    return [eth, wifi]
                return [wifi, eth]

            # Default: round_robin
            idx = self._rr_counter % len(pool)
            self._rr_counter += 1
            primary = pool[idx]
            fallback = pool[(idx + 1) % len(pool)]
            return [primary, fallback]


class MultiLinkProxyServer:
    """Async HTTP/HTTPS + SOCKS5 + per-link pinned proxy server."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        http_port: int = 10808,
        socks_port: int = 10809,
        ethernet_pin_port: int = 10810,
        wifi_pin_port: int = 10811,
        policy: str = "sticky_host",
        ethernet_weight: int = 50,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.host = host
        self.http_port = http_port
        self.socks_port = socks_port
        self.ethernet_pin_port = ethernet_pin_port
        self.wifi_pin_port = wifi_pin_port
        self.selector = LinkSelector(policy=policy, ethernet_weight=ethernet_weight)
        self._log = log_callback or (lambda _msg: None)

        self._stats_lock = threading.Lock()
        self._stats: Dict[str, LinkStats] = {
            "ethernet": LinkStats(),
            "wifi": LinkStats(),
        }

        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._servers: List[asyncio.AbstractServer] = []
        self._started_evt = threading.Event()
        self._start_error: Optional[BaseException] = None
        self._running = False
        self._clients = set()
        self._streams = {}
        self._rules = {}
        self._blocked = set()
        self._limits = {}
        self._next_chunk = {}
        self._abort = threading.Event()

        # Actual bound ports (useful when port=0 in tests)
        self.bound_http_port: int = http_port
        self.bound_socks_port: int = socks_port
        self.bound_ethernet_pin_port: int = ethernet_pin_port
        self.bound_wifi_pin_port: int = wifi_pin_port

    @property
    def is_running(self) -> bool:
        return self._running

    def update_links(self, links: Dict[str, LinkEndpoint]) -> None:
        self.selector.update_links(links)

    def update_policy(self, policy: str, ethernet_weight: int) -> None:
        self.selector.update_policy(policy, ethernet_weight)

    def set_controls(self, rules, blocked, limits):
        self._rules = dict(rules)
        self._limits = dict(limits)
        self.selector.block(blocked)
        self._blocked = set(blocked)
        def cancel_blocked():
            for task, key in tuple(self._streams.items()):
                if key in self._blocked:
                    task.cancel()
        if self._running and self._loop and blocked:
            self._loop.call_soon_threadsafe(cancel_blocked)

    async def _route(self, writer, host, pinned_key):
        rules = self._rules
        if pinned_key or not rules:
            return pinned_key
        match = host_rule(host, rules)
        if match is None and any(name.startswith("app:") for name in rules):
            name = await asyncio.to_thread(client_name, writer.get_extra_info("peername"))
            match = rules.get("app:" + name)
        return None if match == "auto" else match

    async def _handle(self, handler, reader, writer, pin):
        task = asyncio.current_task()
        self._clients.add(task)
        try:
            await handler(reader, writer, pin)
        finally:
            self._clients.discard(task)
            writer.close()

    def set_link_health(self, key: str, healthy: bool) -> None:
        self.selector.set_health(key, healthy)

    def get_stats(self) -> Dict[str, LinkStats]:
        with self._stats_lock:
            return {k: LinkStats(**v.__dict__) for k, v in self._stats.items()}

    def reset_stats(self) -> None:
        with self._stats_lock:
            self._stats = {"ethernet": LinkStats(), "wifi": LinkStats()}

    def start(self, timeout: float = 5.0) -> None:
        if self._running:
            return
        self._next_chunk.clear()
        self._abort.clear()
        self._started_evt.clear()
        self._start_error = None
        self._thread = threading.Thread(target=self._run_loop, name="NetSwitcherProxy", daemon=True)
        self._thread.start()
        if not self._started_evt.wait(timeout=timeout):
            self._abort.set()
            if self._loop:
                self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout)
            raise TimeoutError("Timed out starting MultiLinkProxyServer")
        if self._start_error is not None:
            raise RuntimeError(f"Failed to start proxy server: {self._start_error}") from self._start_error

    def stop(self, timeout: float = 5.0) -> None:
        if not self._running or self._loop is None:
            return
        loop = self._loop

        async def _shutdown() -> None:
            for srv in list(self._servers):
                srv.close()
            clients = tuple(self._clients)
            for task in clients:
                task.cancel()
            if clients:
                await asyncio.gather(*clients, return_exceptions=True)
            for srv in list(self._servers):
                await srv.wait_closed()
            self._servers.clear()
            tasks = [t for t in asyncio.all_tasks(loop) if t is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

        try:
            fut = asyncio.run_coroutine_threadsafe(_shutdown(), loop)
            fut.result(timeout=timeout)
        except Exception as exc:
            self._log(f"Proxy cleanup needed extra time: {exc}")
        finally:
            loop.call_soon_threadsafe(loop.stop)
            if self._thread is not None:
                self._thread.join(timeout=timeout)
            self._running = False
            self._thread = None
            self._loop = None

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._start_servers())
            if self._abort.is_set():
                return
            self._running = True
            self._started_evt.set()
            self._log(
                f"Proxy started — Combined HTTP :{self.bound_http_port}, SOCKS5 :{self.bound_socks_port}, "
                f"Ethernet-only :{self.bound_ethernet_pin_port}, Wi-Fi-only :{self.bound_wifi_pin_port}"
            )
            loop.run_forever()
        except BaseException as exc:
            self._start_error = exc
        finally:
            self._running = False
            for srv in self._servers:
                srv.close()
            self._servers.clear()
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()
            self._started_evt.set()

    async def _start_servers(self) -> None:
        http_srv = await asyncio.start_server(
            lambda r, w: self._handle(self._handle_http_client, r, w, None),
            self.host,
            self.http_port,
        )
        self._servers.append(http_srv)
        socks_srv = await asyncio.start_server(
            lambda r, w: self._handle(self._handle_socks5_client, r, w, None),
            self.host,
            self.socks_port,
        )
        self._servers.append(socks_srv)
        eth_srv = await asyncio.start_server(
            lambda r, w: self._handle(self._handle_http_client, r, w, "ethernet"),
            self.host,
            self.ethernet_pin_port,
        )
        self._servers.append(eth_srv)
        wifi_srv = await asyncio.start_server(
            lambda r, w: self._handle(self._handle_http_client, r, w, "wifi"),
            self.host,
            self.wifi_pin_port,
        )
        self._servers.append(wifi_srv)

        self.bound_http_port = http_srv.sockets[0].getsockname()[1]
        self.bound_socks_port = socks_srv.sockets[0].getsockname()[1]
        self.bound_ethernet_pin_port = eth_srv.sockets[0].getsockname()[1]
        self.bound_wifi_pin_port = wifi_srv.sockets[0].getsockname()[1]

    async def _open_upstream(
        self,
        dest_host: str,
        dest_port: int,
        pinned_key: Optional[str] = None,
        connect_timeout: float = 10.0,
    ) -> Tuple[asyncio.StreamReader, asyncio.StreamWriter, LinkEndpoint]:
        candidates = self.selector.choose(dest_host, pinned_key=pinned_key)
        if not candidates:
            raise ConnectionError("No active network interfaces available for proxy")

        last_exc: Optional[BaseException] = None
        for endpoint in candidates:
            try:
                # Bind the outbound socket to the chosen adapter's IPv4 address.
                # Note: When destination is IPv4 loopback in tests/local use, bind only if compatible.
                local_addr: Optional[Tuple[str, int]] = (endpoint.ipv4, 0)
                family = socket.AF_INET
                try:
                    ip_obj = ipaddress.ip_address(dest_host)
                    if ip_obj.version == 6:
                        raise ConnectionError("Pinned proxy routing requires an IPv4 destination")
                except ValueError:
                    pass

                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(
                        dest_host,
                        dest_port,
                        local_addr=local_addr,
                        family=family,
                    ),
                    timeout=connect_timeout,
                )
                if endpoint.key in self._blocked:
                    writer.close()
                    raise ConnectionError("Usage limit reached")
                return reader, writer, endpoint
            except Exception as exc:
                last_exc = exc
                with self._stats_lock:
                    if endpoint.key in self._stats:
                        self._stats[endpoint.key].errors += 1

        raise ConnectionError(f"All outbound interfaces failed for {dest_host}:{dest_port}: {last_exc}")

    async def _pipe_bidirectional(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
        remote_reader: asyncio.StreamReader,
        remote_writer: asyncio.StreamWriter,
        link_key: str,
    ) -> None:
        task = asyncio.current_task()
        self._streams[task] = link_key
        with self._stats_lock:
            st = self._stats.setdefault(link_key, LinkStats())
            st.active_connections += 1
            st.total_connections += 1

        async def _copy(
            src: asyncio.StreamReader,
            dst: asyncio.StreamWriter,
            is_upload: bool,
        ) -> None:
            try:
                while True:
                    chunk = await src.read(32768)
                    if not chunk:
                        break
                    if link_key in self._blocked:
                        raise ConnectionError("Usage limit reached")
                    rate = self._limits.get(link_key, 0)
                    if rate > 0:
                        now = time.monotonic()
                        start = max(now, self._next_chunk.get(link_key, now))
                        self._next_chunk[link_key] = start + len(chunk) / (rate * 125000)
                        await asyncio.sleep(start - now)
                    dst.write(chunk)
                    await dst.drain()
                    with self._stats_lock:
                        stat = self._stats.setdefault(link_key, LinkStats())
                        if is_upload:
                            stat.bytes_sent += len(chunk)
                        else:
                            stat.bytes_recv += len(chunk)
            except (ConnectionError, asyncio.CancelledError, OSError):
                pass
            finally:
                try:
                    if dst.can_write_eof():
                        dst.write_eof()
                except Exception:
                    pass

        try:
            await asyncio.gather(
                _copy(client_reader, remote_writer, is_upload=True),
                _copy(remote_reader, client_writer, is_upload=False),
                return_exceptions=True,
            )
        finally:
            self._streams.pop(task, None)
            with self._stats_lock:
                st = self._stats.setdefault(link_key, LinkStats())
                st.active_connections = max(0, st.active_connections - 1)
            for writer in (remote_writer, client_writer):
                try:
                    writer.close()
                    await writer.wait_closed()
                except Exception:
                    pass

    async def _handle_http_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
        pinned_key: Optional[str],
    ) -> None:
        try:
            raw_head = await asyncio.wait_for(client_reader.readuntil(b"\r\n\r\n"), timeout=15.0)
        except Exception:
            client_writer.close()
            return

        try:
            header_text = raw_head.decode("latin-1")
            lines = header_text.split("\r\n")
            request_line = lines[0]
            parts = request_line.split(" ", 2)
            if len(parts) != 3:
                client_writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                await client_writer.drain()
                client_writer.close()
                return

            method, target, version = parts
            headers = [line for line in lines[1:] if line]

            if method.upper() == "CONNECT":
                host_port = target
                if ":" in host_port:
                    dest_host, port_str = host_port.rsplit(":", 1)
                    dest_port = int(port_str)
                else:
                    dest_host, dest_port = host_port, 443
                dest_host = dest_host.strip("[]")

                try:
                    remote_reader, remote_writer, endpoint = await self._open_upstream(
                        dest_host, dest_port, pinned_key=await self._route(client_writer, dest_host, pinned_key)
                    )
                except Exception as exc:
                    msg = f"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain\r\n\r\n{exc}".encode("utf-8")
                    client_writer.write(msg)
                    await client_writer.drain()
                    client_writer.close()
                    return

                client_writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await client_writer.drain()
                await self._pipe_bidirectional(
                    client_reader, client_writer, remote_reader, remote_writer, endpoint.key
                )
                return

            # Plain HTTP proxy request
            parsed = urlsplit(target)
            if parsed.hostname:
                dest_host = parsed.hostname
                dest_port = parsed.port or 80
                path = parsed.path or "/"
                if parsed.query:
                    path = f"{path}?{parsed.query}"
            else:
                host_hdr = ""
                for h in headers:
                    if h.lower().startswith("host:"):
                        host_hdr = h.split(":", 1)[1].strip()
                        break
                if not host_hdr:
                    client_writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                    await client_writer.drain()
                    client_writer.close()
                    return
                if ":" in host_hdr:
                    dest_host, port_str = host_hdr.rsplit(":", 1)
                    dest_port = int(port_str)
                else:
                    dest_host, dest_port = host_hdr, 80
                path = target

            try:
                remote_reader, remote_writer, endpoint = await self._open_upstream(
                    dest_host, dest_port, pinned_key=await self._route(client_writer, dest_host, pinned_key)
                )
            except Exception as exc:
                msg = f"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain\r\n\r\n{exc}".encode("utf-8")
                client_writer.write(msg)
                await client_writer.drain()
                client_writer.close()
                return

            # Strip hop-by-hop Proxy-Connection header and forward request
            filtered_headers = [
                h for h in headers if not h.lower().startswith(("proxy-connection:", "proxy-authorization:"))
            ]
            forwarded = f"{method} {path} {version}\r\n" + "\r\n".join(filtered_headers) + "\r\n\r\n"
            remote_writer.write(forwarded.encode("latin-1"))
            await remote_writer.drain()

            with self._stats_lock:
                self._stats.setdefault(endpoint.key, LinkStats()).bytes_sent += len(forwarded)

            await self._pipe_bidirectional(
                client_reader, client_writer, remote_reader, remote_writer, endpoint.key
            )
        except Exception:
            try:
                client_writer.close()
            except Exception:
                pass

    async def _handle_socks5_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
        pinned_key: Optional[str],
    ) -> None:
        try:
            greeting = await asyncio.wait_for(client_reader.readexactly(2), timeout=10.0)
            ver, nmethods = greeting[0], greeting[1]
            if ver != 5:
                client_writer.close()
                return
            methods = await asyncio.wait_for(client_reader.readexactly(nmethods), timeout=10.0)
            if 0 not in methods:
                client_writer.write(b"\x05\xff")
                await client_writer.drain()
                client_writer.close()
                return
            client_writer.write(b"\x05\x00")
            await client_writer.drain()

            req_head = await asyncio.wait_for(client_reader.readexactly(4), timeout=10.0)
            ver, cmd, _rsv, atyp = req_head
            if ver != 5 or cmd != 1:  # Only CONNECT supported
                client_writer.write(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
                await client_writer.drain()
                client_writer.close()
                return

            if atyp == 1:  # IPv4
                raw_addr = await client_reader.readexactly(4)
                dest_host = socket.inet_ntoa(raw_addr)
            elif atyp == 3:  # Domain name
                domain_len = (await client_reader.readexactly(1))[0]
                dest_host = (await client_reader.readexactly(domain_len)).decode("utf-8", errors="replace")
            elif atyp == 4:  # IPv6
                raw_addr = await client_reader.readexactly(16)
                dest_host = socket.inet_ntop(socket.AF_INET6, raw_addr)
            else:
                client_writer.write(b"\x05\x08\x00\x01\x00\x00\x00\x00\x00\x00")
                await client_writer.drain()
                client_writer.close()
                return

            dest_port = struct.unpack("!H", await client_reader.readexactly(2))[0]

            try:
                remote_reader, remote_writer, endpoint = await self._open_upstream(
                    dest_host, dest_port, pinned_key=await self._route(client_writer, dest_host, pinned_key)
                )
            except Exception:
                client_writer.write(b"\x05\x04\x00\x01\x00\x00\x00\x00\x00\x00")
                await client_writer.drain()
                client_writer.close()
                return

            # Reply success
            client_writer.write(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
            await client_writer.drain()

            await self._pipe_bidirectional(
                client_reader, client_writer, remote_reader, remote_writer, endpoint.key
            )
        except Exception:
            try:
                client_writer.close()
            except Exception:
                pass
