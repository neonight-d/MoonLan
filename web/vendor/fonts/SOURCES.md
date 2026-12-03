# The fonts of the page (v0.8.18, GNOME's since v0.8.19)

Eight families, served by MoonLan itself — no font is fetched from the
internet. The browser downloads only the two chosen under "On this
device" (Inter + DejaVu Sans Mono by default); the others are declared
in `web/style.css` and cost nothing until chosen.

| Set | Text | Code, addresses |
|---|---|---|
| `inter-dejavu` (default) | Inter | DejaVu Sans Mono |
| `inter-jetbrains` | Inter | JetBrains Mono |
| `noto` | Noto Sans | Noto Sans Mono |
| `adwaita` (GNOME 48+) | Adwaita Sans | Adwaita Mono |
| `cantarell` (GNOME before 48) | Cantarell | DejaVu Sans Mono |
| `system` | the system's | the system's |
| `custom` | any of the five text fonts | any of the five monospaced |

## Licences, and why subsets are allowed

Each folder holds its family's licence exactly as the release ships it.

A subset in WOFF2 is a Modified Version under the OFL. The OFL-FAQ
(1.1-update8, 2.2) says so of the format alone: "A change in font
format normally is considered modification, and Reserved Font Names
(RFNs) cannot be used" — and a subset changes the font data too. A
Modified Version is allowed (condition 3 of the OFL forbids only a
Reserved Font Name on one), so the rule is: a family whose licence
names a Reserved Font Name is not subset or converted, and would be
served as its release's file, as it is; a family without one may be.
None of the eight names one.

- **Inter, JetBrains Mono, Noto Sans, Noto Sans Mono** — SIL Open Font
  License 1.1. None of the four names a Reserved Font Name: the
  copyright line of each `OFL.txt` / `LICENSE.txt` has no "with
  Reserved Font Name …" clause. A modified version may keep the name,
  so subsets are allowed.
- **Cantarell 0.303.1** — OFL 1.1. `COPYING` begins "Copyright (c)
  2009--2019, The Cantarell Authors" and goes straight on to "This
  Font Software is licensed under the SIL Open Font License, Version
  1.1." — no Reserved Font Name. The rest of `COPYING` is the
  Apache 2.0 notice of the release's build scripts, not of the font.
- **Adwaita Sans and Adwaita Mono 51.0** — OFL 1.1, one `LICENSE` for
  both: the copyright lines of the Inter Project Authors (Adwaita Sans
  is Inter's variant), of Renzhi Li (Adwaita Mono is Iosevka's) and of
  the two GNOME authors, then "This Font Software is licensed under the
  SIL Open Font License, Version 1.1." — no Reserved Font Name. Each
  folder has its own copy.
- **DejaVu Sans Mono** — the Bitstream Vera licence (with the Arev
  licence for glyphs taken from Arev), the DejaVu changes in the public
  domain. A modified font may not be named with "Bitstream" or "Vera"
  (nor "Tavmjong Bah" or "Arev"); "DejaVu Sans Mono" has none of them,
  so a subset is allowed.

## What is in a subset

Every file below is a subset of the release's font to these characters;
whatever is missing from it the browser takes from a system font:

- Basic Latin, Latin-1 and Latin Extended-A: U+0020–007E, U+00A0–017F;
- Cyrillic: U+0400–04FF;
- General Punctuation: U+2000–206F;
- the signs the page uses: № U+2116, → U+2192, ▸ U+25B8, ▾ U+25BE,
  ✓ U+2713, ✕ U+2715, ★ U+2605, ☆ U+2606, ⓘ U+24D8 (· « » are
  Latin-1, — and … General Punctuation).

The layout features are pyftsubset's defaults. Inter, Noto Sans,
Adwaita Sans and Cantarell are variable fonts cut to the weights the
page uses, 400 to 700 (600 for its semibold labels, 700 for headings
and bold): one such file is smaller than a static regular and semibold
together (Inter 50 KB against 82 KB, Noto Sans 52 KB against 55 KB);
Cantarell's release has no static files at all. The optical size of
Inter and Adwaita Sans is fixed at 14, their text size. The monospaced
families are a static 400 and 700. Cantarell is a CFF2 font and stays
one; the others are TrueType.

GNOME's fonts were cut with `SOURCE_DATE_EPOCH=1764720000`: the
instancer writes the time into `head.modified`, and a fixed one makes
the same file of the same release every time.

Made with fontTools 4.69.1 and brotli 1.2.1 — a developer's tool, not
a dependency of MoonLan:

```sh
U="U+0020-007E,U+00A0-00FF,U+0100-017F,U+0400-04FF,U+2000-206F,U+2116,U+2192,U+25B8,U+25BE,U+2713,U+2715,U+2605,U+2606,U+24D8"
sub() { pyftsubset "$1" --unicodes="$U" --flavor=woff2 --output-file="$2"; }
fonttools varLib.instancer InterVariable.ttf wght=400:700 opsz=14 -o inter.ttf
sub inter.ttf inter/Inter-Variable-400-700.woff2
fonttools varLib.instancer "NotoSans[wght].ttf" wght=400:700 -o noto.ttf
sub noto.ttf noto-sans/NotoSans-Variable-400-700.woff2
sub DejaVuSansMono.ttf dejavu-sans-mono/DejaVuSansMono.woff2   # and -Bold
sub JetBrainsMono-Regular.ttf jetbrains-mono/JetBrainsMono-Regular.woff2   # and -Bold
sub NotoSansMono-Regular.ttf noto-sans-mono/NotoSansMono-Regular.woff2   # and -Bold
# GNOME's (v0.8.19)
export SOURCE_DATE_EPOCH=1764720000
fonttools varLib.instancer prebuilt/Cantarell-VF.otf wght=400:700 -o cantarell.otf
sub cantarell.otf cantarell/Cantarell-Variable-400-700.woff2
fonttools varLib.instancer sans/AdwaitaSans-Regular.ttf wght=400:700 opsz=14 -o adwaita-sans.ttf
sub adwaita-sans.ttf adwaita-sans/AdwaitaSans-Variable-400-700.woff2
sub mono/AdwaitaMono-Regular.ttf adwaita-mono/AdwaitaMono-Regular.woff2   # and -Bold
```

## Where each file comes from

SHA-256 of the release archive, of the font taken from it, and of the
file here. `tests/test_fonts.py` holds the last column to the files.

### Inter 4.1

Release: <https://github.com/rsms/inter/releases/tag/v4.1>, archive
`Inter-4.1.zip`
`9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `inter/Inter-Variable-400-700.woff2` | `InterVariable.ttf` | `4989b125924991b90d05b2d16e0e388c48f7d5bb8b30539bbf9c755278d0ccaf` | `12fea7ff2305d5159de49971e4a852ac0e373d4da12759d2a7c76cf9ca9e280f` |
| `inter/LICENSE.txt` | `LICENSE.txt` | unchanged | `262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a` |

### DejaVu Sans Mono 2.37

Release: <https://github.com/dejavu-fonts/dejavu-fonts/releases/tag/version_2_37>,
archive `dejavu-fonts-ttf-2.37.zip`
`7576310b219e04159d35ff61dd4a4ec4cdba4f35c00e002a136f00e96a908b0a`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `dejavu-sans-mono/DejaVuSansMono.woff2` | `ttf/DejaVuSansMono.ttf` | `b4a6c3e4faab8773f4ff761d56451646409f29abedd68f05d38c2df667d3c582` | `4d7636c7c497ef5e2f6c58560cbd693c44bd661b9104aa390950c938b71105e1` |
| `dejavu-sans-mono/DejaVuSansMono-Bold.woff2` | `ttf/DejaVuSansMono-Bold.ttf` | `bce60f1b4421acd9ea51ba6623d7024ecbe6817a953e3654df62a5e6bdf8f769` | `c94e1b65ce5e228cd7b89c95f3d5a3ce554d178001cddce2951319ffe480830f` |
| `dejavu-sans-mono/LICENSE` | `LICENSE` | unchanged | `7a083b136e64d064794c3419751e5c7dd10d2f64c108fe5ba161eae5e5958a93` |

### JetBrains Mono 2.304

Release: <https://github.com/JetBrains/JetBrainsMono/releases/tag/v2.304>,
archive `JetBrainsMono-2.304.zip`
`6f6376c6ed2960ea8a963cd7387ec9d76e3f629125bc33d1fdcd7eb7012f7bbf`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `jetbrains-mono/JetBrainsMono-Regular.woff2` | `fonts/ttf/JetBrainsMono-Regular.ttf` | `a0bf60ef0f83c5ed4d7a75d45838548b1f6873372dfac88f71804491898d138f` | `103f8502f978e29a9c7cd5923ed65cd7ab1856a80528283ad855ba2442e14b12` |
| `jetbrains-mono/JetBrainsMono-Bold.woff2` | `fonts/ttf/JetBrainsMono-Bold.ttf` | `5590990c82e097397517f275f430af4546e1c45cff408bde4255dad142479dcb` | `0dec71fdf7987d9b599df28ae96f7da4bcb50887803f5ccddd5a9bc5f4d87dc5` |
| `jetbrains-mono/OFL.txt` | `OFL.txt` | unchanged | `30f0c136e3c88e422d0791acd97238870f9054a9729bc34cf2ff0d4ed8cac4ad` |

### Noto Sans 2.015

Release: <https://github.com/notofonts/latin-greek-cyrillic/releases/tag/NotoSans-v2.015>,
archive `NotoSans-v2.015.zip`
`0c34df072a3fa7efbb7cbf34950e1f971a4447cffe365d3a359e2d4089b958f5`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `noto-sans/NotoSans-Variable-400-700.woff2` | `NotoSans/unhinted/slim-variable-ttf/NotoSans[wght].ttf` | `fb53504de62e767a54695416123d68d67f71c9b69722175184ad56e7dd13547b` | `ec3cf449c846657224e07b47859fc14ec306ce417001c5bf34dc87c3ffa46fd4` |
| `noto-sans/OFL.txt` | `OFL.txt` | unchanged | `cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a` |

### Noto Sans Mono 2.014

Release: <https://github.com/notofonts/latin-greek-cyrillic/releases/tag/NotoSansMono-v2.014>,
archive `NotoSansMono-v2.014.zip`
`090cf6c5e03f337a755630ca888b1fef463e64ae7b33ee134e9309c05f978732`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `noto-sans-mono/NotoSansMono-Regular.woff2` | `NotoSansMono/hinted/ttf/NotoSansMono-Regular.ttf` | `65b5e2b2c4a1fba9ae8be1f026cb35b03dcb8886d9b2a4147054fde12f7e767d` | `a41422a086929cf7b56944964b1ea689cc642e97b0914969db1e2d01fb544198` |
| `noto-sans-mono/NotoSansMono-Bold.woff2` | `NotoSansMono/hinted/ttf/NotoSansMono-Bold.ttf` | `a21ea0ba6ea49fda7b34ca39a504b487f1130885d36e1a4f9f4255b3ba6994bc` | `ffc3b336f74622ec9b47546c9002762b6cec3dbb002cad48ef6d476b76774010` |
| `noto-sans-mono/OFL.txt` | `OFL.txt` | unchanged | `cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a` |

### Cantarell 0.303.1

Release: <https://download.gnome.org/sources/cantarell-fonts/0.303/cantarell-fonts-0.303.1.tar.xz>
(GNOME's own release of `gitlab.gnome.org/GNOME/cantarell-fonts`)
`f9463a0659c63e57e381fdd753cf1929225395c5b49135989424761830530411`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `cantarell/Cantarell-Variable-400-700.woff2` | `prebuilt/Cantarell-VF.otf` | `257cafd9c63c0c29f77b357eb4143f574149ac45e26596c3db9997451a64fbb0` | `dfad0ae7ac102f089faed80952823a402468f24c9d24552c06aa0f56cfc2fd62` |
| `cantarell/COPYING` | `COPYING` | unchanged | `60a338a665cb02a815a3727518eb8f176980d2979b717f2143cc2f011bbeafea` |

### Adwaita Sans 51.0 and Adwaita Mono 51.0

Release: <https://download.gnome.org/sources/adwaita-fonts/51/adwaita-fonts-51.0.tar.xz>
(GNOME's own release of `gitlab.gnome.org/GNOME/adwaita-fonts`)
`fa104ae2c1b96580d322f563ffe8b2dfca5296b0eca4971efd2d8011405123d2`.

| File here | Source in the archive | Source SHA-256 | File SHA-256 |
|---|---|---|---|
| `adwaita-sans/AdwaitaSans-Variable-400-700.woff2` | `sans/AdwaitaSans-Regular.ttf` | `8381c33b9a44f066f2b99dba3d416a2342891e28c956a35dfd8d16ee2987e6d4` | `d627528d79e4bb8d0df3ae8795e4de731b95cbb08d492e27da4249afecc71f1b` |
| `adwaita-sans/LICENSE` | `LICENSE` | unchanged | `459687971d21c53923c1d1c9c062ec273a7ea03226b36195b79ec6af7d98dc81` |
| `adwaita-mono/AdwaitaMono-Regular.woff2` | `mono/AdwaitaMono-Regular.ttf` | `ffc549b7fc28057d624086111f1ba0b1f752d2d7ff7c5363dfa064e4dca17d47` | `af9fd137aed4157b98a717bfd340e276bccfe15c9d2a7b446d1bea9b1f3b5851` |
| `adwaita-mono/AdwaitaMono-Bold.woff2` | `mono/AdwaitaMono-Bold.ttf` | `9963c9a54805dd29cd803aa5f816c9f7c74c7bdae015467a485ae729868d2325` | `cfd3fd48c61e6fa876927b292520e6d2a2542d64190c60edefcf118a6bb935ad` |
| `adwaita-mono/LICENSE` | `LICENSE` | unchanged | `459687971d21c53923c1d1c9c062ec273a7ea03226b36195b79ec6af7d98dc81` |
