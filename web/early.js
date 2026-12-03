/* MoonLan: what has to be on <html> before the first paint (v0.8.18).

   Loaded in <head>, before style.css, as a file of its own: the
   Content-Security-Policy runs no inline script.

   - "webkit-scrollbars": the thin scrollbars of style.css are for
     Chrome, Edge, Opera and Safari, whose user agent says AppleWebKit.
     Firefox says it nowhere, on a computer or on Android, and keeps
     its own floating scrollbars.
   - data-font-ui and data-font-mono (v0.8.19): the text font and the
     monospaced one chosen under "On this device" — a set, or "Custom…"
     with a family of each kind — set here, or the page is drawn in the
     default fonts first and then changes. data-fonts keeps the set's
     name, or "custom". app.js sets them again when the choice changes;
     its FONT_SETS, FONT_UI and FONT_MONO have the same names, which
     tests/test_early.py holds to these tables. Anything unknown is the
     default. */
(function () {
  var root = document.documentElement;
  if (/AppleWebKit/.test(navigator.userAgent)) root.classList.add("webkit-scrollbars");
  var SETS = {
    "inter-dejavu": ["inter", "dejavu-mono"],
    "inter-jetbrains": ["inter", "jetbrains-mono"],
    "noto": ["noto-sans", "noto-mono"],
    "adwaita": ["adwaita-sans", "adwaita-mono"],
    "cantarell": ["cantarell", "dejavu-mono"],
    "system": ["system", "system"]
  };
  var UI = ["inter", "adwaita-sans", "cantarell", "noto-sans", "system"];
  var MONO = ["dejavu-mono", "jetbrains-mono", "adwaita-mono", "noto-mono", "system"];
  var read = function (key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  };
  var chosen = read("moonlan-fonts");
  var pair = SETS["inter-dejavu"];
  if (chosen === "custom") {
    var ui = read("moonlan-font-ui");
    var mono = read("moonlan-font-mono");
    pair = [UI.indexOf(ui) >= 0 ? ui : pair[0], MONO.indexOf(mono) >= 0 ? mono : pair[1]];
  } else if (Object.prototype.hasOwnProperty.call(SETS, chosen)) {
    pair = SETS[chosen];
  } else {
    chosen = "inter-dejavu";
  }
  root.setAttribute("data-fonts", chosen);
  root.setAttribute("data-font-ui", pair[0]);
  root.setAttribute("data-font-mono", pair[1]);
})();
