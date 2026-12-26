import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
mkdirSync("dist", { recursive: true });
execFileSync(process.execPath, [require.resolve("typescript/bin/tsc")], { stdio: "inherit" });
for (const name of ["index.html", "style.css"]) copyFileSync("src/" + name, "dist/" + name);
if (readdirSync("dist").sort().join() !== "demo.js,index.html,style.css") {
  throw Error("Unexpected deployment files. Inspect dist before publishing.");
}
