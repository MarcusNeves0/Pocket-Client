// Monta o site publicado (cloud/public): a interface do celular (../web) + o download do PC.
// O .exe fica fora de web/ porque o próprio .exe embute a pasta web/ (senão ele se incluiria).
// Roda sozinho antes do "wrangler deploy" e do "wrangler dev" (build.command no wrangler.jsonc).
import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";

const out = new URL("./public/", import.meta.url);
rmSync(out, { recursive: true, force: true });
cpSync(new URL("../web/", import.meta.url), out, { recursive: true });

const exe = new URL("./downloads/PocketClient.exe", import.meta.url);
if (existsSync(exe)) {
  mkdirSync(new URL("./download/", out), { recursive: true });
  cpSync(exe, new URL("./download/PocketClient.exe", out));
} else {
  console.warn("Aviso: cloud/downloads/PocketClient.exe não existe; o site vai sem o download.");
}
console.log("Site montado em cloud/public");
