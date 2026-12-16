const menu = document.querySelector("#menu");
const nav = document.querySelector("#nav");
function setMenu(open) {
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
  nav.classList.toggle("open", open);
}
menu.addEventListener("click", () => {
  setMenu(menu.getAttribute("aria-expanded") !== "true");
  if (nav.classList.contains("open")) nav.querySelector("a").focus();
});
nav.addEventListener("click", () => setMenu(false));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && nav.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});
document.documentElement.classList.add("enhanced");

const views = document.querySelector(".views");
if (views) {
  const screen = document.querySelector("#screen");
  const caption = document.querySelector("#caption");
  const fullView = document.querySelector("#full-view");
  const shots = {
    overview: [screen.alt, caption.textContent],
    profiles: ["Saved profiles and Windows startup preferences.", "Choose a preset for gaming, streaming, downloads or everyday use."],
    traffic: ["Wi-Fi allowance, speed limits and app routing rules.", "Set a monthly Wi-Fi allowance and route traffic from proxy-aware apps."],
    diagnostics: ["Connection checks for Ethernet and Wi-Fi.", "Check the router, internet connection and DNS when a link seems slow."]
  };
  const buttons = views.querySelectorAll("button");
  for (const button of buttons) {
    button.addEventListener("click", () => {
      const key = button.dataset.shot;
      screen.src = "images/v2-" + key + ".png";
      fullView.href = screen.src;
      [screen.alt, caption.textContent] = shots[key];
      for (const item of buttons) item.setAttribute("aria-pressed", String(item === button));
    });
  }
  views.hidden = false;
}

// The stable download URLs work independently of this optional label.
const version = document.querySelector("#version");
if (version) {
  fetch("https://api.github.com/repos/Lionelapex/net-switcher/releases/latest", { credentials: "omit" })
    .then(response => response.ok ? response.json() : null)
    .then(release => {
      if (release?.tag_name) version.textContent = release.tag_name;
    })
    .catch(() => { /* Keep the static release label if GitHub is unavailable. */ });
}
