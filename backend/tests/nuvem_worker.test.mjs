// Teste do site na internet (app/assets/nuvem/worker.js). Roda com `node --test` (o pytest chama).
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { quemEntrou } from "../app/assets/nuvem/worker.js";

const EQUIPE = "minha-equipe.cloudflareaccess.com";
const AUD = "aud-do-app";

const par = await crypto.subtle.generateKey(
  { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
  true,
  ["sign", "verify"],
);
const outroPar = await crypto.subtle.generateKey(
  { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
  true,
  ["sign", "verify"],
);
const jwk = { ...(await crypto.subtle.exportKey("jwk", par.publicKey)), kid: "k1" };

const b64url = (bytes) => Buffer.from(bytes).toString("base64url");
async function cracha(dados, chave = par.privateKey) {
  const cabeca = b64url(JSON.stringify({ alg: "RS256", kid: "k1" }));
  const corpo = b64url(JSON.stringify(dados));
  const assinatura = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", chave, new TextEncoder().encode(`${cabeca}.${corpo}`));
  return `${cabeca}.${corpo}.${b64url(new Uint8Array(assinatura))}`;
}
const buscar = async (url) => {
  assert.equal(url, `https://${EQUIPE}/cdn-cgi/access/certs`);
  return new Response(JSON.stringify({ keys: [jwk] }));
};
globalThis.fetch = buscar;

const bom = () => ({ aud: [AUD], iss: `https://${EQUIPE}`, exp: Date.now() / 1000 + 600, email: "eu@exemplo.com" });
const env = { EQUIPE, AUD, BALDE: balde({ "dados/obras.json": "[1]", "site/index.html": "<html>app</html>" }) };

function balde(objetos) {
  return {
    async get(chave) {
      if (!(chave in objetos)) return null;
      return { body: objetos[chave], httpEtag: '"x"', writeHttpMetadata() {} };
    },
  };
}
function pedido(caminho, token, metodo = "GET") {
  const headers = token ? { "Cf-Access-Jwt-Assertion": token } : {};
  return new Request(`https://tradutor.exemplo.workers.dev${caminho}`, { method: metodo, headers });
}

test("crachá válido entra", async () => {
  assert.equal(await quemEntrou(pedido("/", await cracha(bom())), env, buscar), "eu@exemplo.com");
  const r = await worker.fetch(pedido("/api/obras", await cracha(bom())), env);
  assert.equal(r.status, 200);
  assert.equal(await r.text(), "[1]");
  const tela = await worker.fetch(pedido("/obras/3", await cracha(bom())), env);
  assert.equal(await tela.text(), "<html>app</html>");
  const modo = await (await worker.fetch(pedido("/api/modo", await cracha(bom())), env)).json();
  assert.equal(modo.nuvem, true);
});

test("sem crachá, crachá falso, vencido, de outra equipe ou de outro app: nada", async () => {
  const ruins = [
    null,
    "abc.def.ghi",
    await cracha(bom(), outroPar.privateKey),
    await cracha({ ...bom(), exp: Date.now() / 1000 - 10 }),
    await cracha({ ...bom(), iss: "https://outra.cloudflareaccess.com" }),
    await cracha({ ...bom(), aud: ["outro-app"] }),
  ];
  for (const token of ruins) {
    assert.equal(await quemEntrou(pedido("/", token), env, buscar), null);
    assert.equal((await worker.fetch(pedido("/api/obras", token), env)).status, 401);
    assert.equal((await worker.fetch(pedido("/", token), env)).status, 403);
  }
});

test("sem a configuração do Access, fica trancado", async () => {
  const semConfig = { ...env, EQUIPE: "", AUD: "" };
  assert.equal((await worker.fetch(pedido("/api/obras", await cracha(bom())), semConfig)).status, 401);
});

test("e-mail fixado: outro e-mail não entra", async () => {
  const comEmail = { ...env, EMAIL: "dona@exemplo.com" };
  assert.equal(await quemEntrou(pedido("/", await cracha(bom())), comEmail, buscar), null);
  assert.ok(await quemEntrou(pedido("/", await cracha({ ...bom(), email: "Dona@exemplo.com" })), comEmail, buscar));
});

test("só leitura: mudar algo é recusado", async () => {
  const r = await worker.fetch(pedido("/api/capitulos/1/processar", await cracha(bom()), "POST"), env);
  assert.equal(r.status, 403);
  assert.equal((await r.json()).codigo, "nuvem");
});
