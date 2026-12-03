/* MoonLan: what has to be on <html> before the first paint (v0.8.18).

   Loaded in <head>, before style.css, as a file of its own: the
   Content-Security-Policy runs no inline script.

   - "webkit-scrollbars": the thin scrollbars of style.css are for
     Chrome, Edge, Opera and Safari, whose user agent says AppleWebKit.
     Firefox says it nowhere, on a computer or on Android, and keeps
     its own floating scrollbars.
   - data-fonts: the set of fonts chosen under "On this device" — set
     here, or the page is drawn in the default set first and then
     changes. app.js sets it again when the set changes; its FONT_SETS
     has the same four names, which tests/test_early.py holds to this
     list. */
(function () {
  var root = document.documentElement;
  if (/AppleWebKit/.test(navigator.userAgent)) root.classList.add("webkit-scrollbars");
  var sets = ["inter-dejavu", "inter-jetbrains", "noto", "system"];
  var chosen = null;
  try {
    chosen = localStorage.getItem("moonlan-fonts");
  } catch (e) {
    chosen = null;
  }
  root.setAttribute("data-fonts", sets.indexOf(chosen) >= 0 ? chosen : "inter-dejavu");
})();
