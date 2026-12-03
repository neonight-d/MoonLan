# The fonts of the page (v0.8.18)

Five families, served by MoonLan itself — no font is fetched from the
internet. The browser downloads only the set chosen under "On this
device" (Inter + DejaVu Sans Mono by default); the other sets are
declared in `web/style.css` and cost nothing until chosen.

| Set | Text | Code, addresses |
|---|---|---|
| `inter-dejavu` (default) | Inter | DejaVu Sans Mono |
| `inter-jetbrains` | Inter | JetBrains Mono |
| `noto` | Noto Sans | Noto Sans Mono |
| `system` | the system's | the system's |

## Licences, and why subsets are allowed

Each folder holds its family's licence exactly as the release ships it.

- **Inter, JetBrains Mono, Noto Sans, Noto Sans Mono** — SIL Open Font
  License 1.1. None of the four names a Reserved Font Name: the
  copyright line of each `OFL.txt` / `LICENSE.txt` has no "with
  Reserved Font Name …" clause. A modified version may keep the name,
  so subsets are allowed.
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

The layout features are pyftsubset's defaults. Inter and Noto Sans are
variable fonts cut to the weights the page uses, 400 to 700 (600 for
its semibold labels, 700 for headings and bold): one such file is
smaller than a static regular and semibold together (Inter 50 KB
against 82 KB, Noto Sans 52 KB against 55 KB). Inter's optical size is
fixed at 14, its text size. The monospaced families are a static 400
and 700.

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
