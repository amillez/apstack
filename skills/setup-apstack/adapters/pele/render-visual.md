# Render a visual with Pele

**Works when** `node --version` prints 20 or later, `npm --version` prints a version, and `npm view pele@1.9.0 version` prints `1.9.0`. The last command and the install need the network. A render does not.

**With another renderer,** the charts of the `statechart` skill get no colors until that renderer's own adapter sets them. The colors for its states, bug paths, and proof steps are in this adapter only.

Pele is an npm package that turns Mermaid text into SVG. The commands use version 1.9.0, the version that upstream pins.

## Find the rendering text

`render.md` is upstream's text for the charts of the `statechart` skill: the install, the limits, and the colors. It is at `adapters/pele/render.md` in the folder of the `setup-apstack` skill. Setup copies this file into the configuration folder and leaves `render.md` where it is. So find the `setup-apstack` folder in the skill folders that your harness's facts sheet names, and read `render.md` from there. When you run another apstack skill, `setup-apstack` is the sibling of its folder.

## Install Pele

Install it once, in a folder outside the repository. `<folder>` is that folder's absolute path.

```sh
mkdir -p <folder>
npm install --prefix <folder> --save-exact pele@1.9.0
```

Write this script to `<folder>/render.mjs`. It passes the limits from `render.md`, and puts the CSS block from `render.md` first inside the root `<svg>` element.

```js
import fs from "node:fs";
import { render } from "pele";

const [input, guide, output] = process.argv.slice(2);
const css = fs.readFileSync(guide, "utf8").match(/```css\n([\s\S]*?)```/)[1];
const { svg } = render(fs.readFileSync(input, "utf8"), {
  limit: 1_000_000,
  outputLimit: 8_000_000,
  maxEdges: 10_000,
});
fs.writeFileSync(output, svg.replace(/^<svg [^>]*>/, (open) => `${open}<style>\n${css}</style>`));
```

## Render

```sh
node <folder>/render.mjs <chart>.mmd <setup-apstack>/adapters/pele/render.md <chart>.svg
```

Write the SVG to the output path that the caller gives. With no path, write it beside the `.mmd` file with the same base name.

When Pele cannot draw the text, the command prints a `PeleError`, exits 1, and writes no file. Show the user the Mermaid text and the error.

## Inputs and output formats

- **Input.** Mermaid text. Pele supports every diagram type built into Mermaid 12.1.0. The first line of the text sets the kind of picture.
- **Numbers.** Pele reads no data file. Write the numbers as Mermaid text, such as `xychart` for bars and lines or `pie` for shares. A kind of picture that Mermaid has no diagram type for is `unsupported`.
- **Output.** SVG only. PNG and every other image format are `unsupported`.

## Size limits

| Limit | Pele's default | In the script | Option |
| --- | --- | --- | --- |
| Characters of Mermaid text | 50,000 | 1,000,000 | `limit` |
| Characters of SVG | 4,000,000 | 8,000,000 | `outputLimit` |
| Edges, in flowcharts and `agentflow` | 5,000 | 10,000 | `maxEdges` |

Above a limit, Pele throws a `PeleError` with the code `limit`. For a larger diagram, raise the option in the script.

## Colors

- Pele reads its base colors from `--pele-*` CSS variables on `.pele`, the class of the root `<svg>` element. The CSS block in `render.md` sets them, and the script puts that block in every SVG.
- The block has a light and a dark theme. The SVG follows the theme of the program that shows it, through `prefers-color-scheme`. It has no background of its own, so the page behind it shows through.
- The block also colors the classes that the `statechart` skill writes into its charts.
- Pele ignores Mermaid `theme`. For another diagram, set colors in its text with `classDef` or `style`. Those colors stay the same in both themes.
- The [Pele theming reference](https://pele.run/theming) lists every variable. It describes the newest version of Pele.

## Show the result

Give the user the path of each SVG. A browser opens it. Pele has no command that shows a picture in the reply, so that is `unsupported` here.
