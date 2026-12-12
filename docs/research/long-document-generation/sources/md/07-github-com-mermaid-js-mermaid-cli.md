This is a command-line interface (CLI) for [mermaid](https://mermaid.js.org/). It takes a mermaid definition file as input and generates an SVG/PNG/PDF file as output. There's basic support for converting mermaid code blocks embedded within Markdown files.
npm install -g @mermaid-js/mermaid-cliConvert Mermaid mmd Diagram File To SVG
mmdc -i input.mmd -o output.svgNote
See
[Alternative installations](#alternative-installations)if you don't want to install the package globally.Locate how to call the mmdc executable for your preferred method i.e. Docker, Yarn, NPM, local install, etc.
mmdc -i input.mmd -o output.png -t dark -b transparentmermaid-cli supports two different ways to add [custom icon packs to mermaid](https://mermaid.js.org/config/icons.html):
- Icon packs installed via npm install, e.g.[@iconify-json/logos](https://www.npmjs.com/package/@iconify-json/logos). These can be used via the--iconPacks @iconify-json/logos.
- Icon packs accessible via URI. These can either be URLs or local file://URIs to local files. For example, to download the above[@iconify-json/logos](https://www.npmjs.com/package/@iconify-json/logos)package from a CDN like[jsDelivr](https://www.jsdelivr.com/), you can do--iconPacksAndUrls logos#https://cdn.jsdelivr.net/npm/@iconify-json/logos@1.2.14/icons.json.
The --cssFile option can be used to inline some custom CSS. It's passed to [Mermaid's  themeCSS config option](https://mermaid.js.org/config/schema-docs/config.html#themecss).
Please see [./test-positive/flowchart1.css](/mermaid-js/mermaid-cli/blob/master/test-positive/flowchart1.css) for an example of a CSS file that has animations.
Warning: Inline CSS files may be blocked by your browser, depending on the [HTTP Content-Security-Policy header](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Security-Policy) of the website that hosts your SVG.
mmdc --input test-positive/flowchart1.mmd --cssFile test-positive/flowchart1.css -o docs/animated-flowchart.svgThe --size value can be used to attempt to create a PNG of the given size,
by setting a max-width on the SVG.
For narrow diagrams, this would decide set the max height, and for wide diagrams, this will set the max width.
For example, the following command will create a PNG of height 4000px:
mmdc --input test-positive/flowchart1.mmd --size 4000 -o output.png![Note]
This may not work with all diagram types and/or may require
[to be set in the diagram's config.](https://mermaid.js.org/config/schema-docs/config.html#usemaxwidth-1)useMaxWidth: true
mmdc -i readme.template.md -o readme.mdThis command transforms a markdown file itself. The mermaid-cli will find the mermaid diagrams, create SVG files from them and refer to those in the markdown output.
This:
### Some markdown
```mermaid
graph
   [....]
```
### Some more markdown
```mermaid
sequenceDiagram
   [....]
```
### Mermaid with custom title/desc
```mermaid
graph
   accTitle: My title here
   accDescr: My description here
   A-->B
```Becomes:
### Some markdown
![diagram](./readme-1.svg)
### Some more markdown
![diagram](./readme-2.svg)
### Mermaid with custom title/desc
![My description here](./readme-3.svg "My title here")You can easily pipe input from stdin. This example shows how to use a heredoc to send a diagram as stdin to mermaid-cli (mmdc).
cat << EOF  | mmdc --input -
    graph TD
    A[Client] --> B[Load Balancer]
EOFmmdc -hdocker pull minlag/mermaid-clior pull from Github Container Registry
docker pull ghcr.io/mermaid-js/mermaid-cli/mermaid-clior e.g. version 8.8.0
docker pull minlag/mermaid-cli:8.8.0The container looks for input files in /data. So for example, if you have a
diagram defined on your system in /path/to/diagrams/diagram.mmd, you can use
the container to generate an SVG file as follows:
docker run --rm -u `id -u`:`id -g` -v /path/to/diagrams:/data minlag/mermaid-cli -i diagram.mmdOr, if using [Podman](https://podman.io/), instead do:
podman run --userns keep-id --user ${UID} --rm -v /path/to/diagrams:/data:z ghcr.io/mermaid-js/mermaid-cli/mermaid-cli -i diagram.mmdThe key differences in the podman command versus the docker command are:
- The addition of the --userns keep-idargument. This allows the container to keep the same UID as the current user's UID in the container namespace instead of mapping to a subuid. To learn more, see theuserns=modedocumentation
- The addition of :zto the end of the volume mapping. This instructs podman to relabel the files in the volume with the SELinux labelcontainer_file_t, which allows processes in the container to access the files. See the "Labeling Volume Mounts" section of[podman-run (1)](https://docs.podman.io/en/latest/markdown/podman-run.1.html#volume-v-source-volume-host-dir-container-dir-options)for more info.
In previous version, the input files were mounted in /home/mermaidcli. You can
restore this behaviour with the --workdir option:
docker run [...] --workdir=/home/mermaidcli minlag/mermaid-cli [...]It's possible to call mermaid-cli via a Node.JS API.
Please be aware that the NodeJS API is not covered by semver, as mermaid-cli follows
mermaid's versioning.
import { run } from "@mermaid-js/mermaid-cli";
await run(
    "input.mmd",
    "output.svg", // {optional options},
);Some people are [having issues](https://github.com/mermaidjs/mermaid.cli/issues/15)
installing this tool globally. Installing it locally is an alternative solution:
npm install @mermaid-js/mermaid-cli
./node_modules/.bin/mmdc -h
[ npx](https://www.npmjs.com/package/npx) is installed by default with NPM. It
downloads and runs commands at the same time. To use Mermaid CLI with npx, you
need to use the 
-p flag because the package name is different than the command
it installs (mmdc). npx -p @mermaid-js/mermaid-cli mmdc -hInstall with [brew](https://brew.sh)
Warning
This method of installation is no longer supported. For more details, see the
[discussion](https://github.com/mermaid-js/mermaid-cli/issues/288). An old version of mermaid-cli can be installed with brew.brew install mermaid-cli
- [Linux sandbox issue](/mermaid-js/mermaid-cli/blob/master/docs/linux-sandbox-issue.md)
- [Docker permission denied issue](/mermaid-js/mermaid-cli/blob/master/docs/docker-permission-denied.md)
- [How to setup up mermaid to use already installed chromium?](/mermaid-js/mermaid-cli/blob/master/docs/already-installed-chromium.md)
Contributions are welcome. See the [contribution guide](/mermaid-js/mermaid-cli/blob/master/CONTRIBUTING.md).