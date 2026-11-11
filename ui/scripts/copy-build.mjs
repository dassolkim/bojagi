// Replace src/airt/web with the static export so `airt serve` needs no Node.
import { cpSync, existsSync, readdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "out");
const dest = join(root, "..", "src", "airt", "web");
if (!existsSync(join(out, "index.html"))) throw new Error("ui/out/index.html missing: run next build first");
for (const f of readdirSync(dest)) rmSync(join(dest, f), { recursive: true, force: true });
cpSync(out, dest, { recursive: true });
console.log(`copied ${out} -> ${dest}`);
