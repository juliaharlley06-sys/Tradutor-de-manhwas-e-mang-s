// Site na internet do Tradutor (Cloudflare Worker): só para ler, de qualquer aparelho, com o
// computador desligado. Enviado pelo app (backend/app/services/nuvem.py); não editar no painel.
//
// Quem pode entrar: a usuária, pelo login do Cloudflare Access (código no e-mail). Este programa
// confere o "crachá" que o Access põe em cada pedido (um JWT assinado) contra a equipe (EQUIPE) e o
// app (AUD) do Access. Sem essa configuração, ou com crachá inválido, não mostra nada: mesmo que a
// proteção seja desligada no painel por engano, as obras não ficam abertas.
//
// O que fica no armazenamento (R2, ligado como BALDE), enviado pelo computador:
//   site/...                 a interface (o mesmo app do computador, em modo "só leitura")
//   dados/obras.json         lista de obras
//   dados/obra-<id>.json     obra com os capítulos publicados
//   dados/capitulo-<id>.json capítulo com as páginas
//   img/...                  páginas e capas (nomes mudam quando a imagem muda)

const JSON_HEADERS = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" };

let certificados = null; // { quando, chaves: Map<kid, CryptoKey> }

function base64url(texto) {
  const b64 = texto.replace(/-/g, "+").replace(/_/g, "/");
  const binario = atob(b64 + "===".slice((b64.length + 3) % 4));
  return Uint8Array.from(binario, (c) => c.charCodeAt(0));
}

async function chavesDaEquipe(equipe, buscar) {
  if (certificados && Date.now() - certificados.quando < 3600_000) return certificados.chaves;
  const resposta = await buscar(`https://${equipe}/cdn-cgi/access/certs`);
  if (!resposta.ok) throw new Error("certificados");
  const { keys } = await resposta.json();
  const chaves = new Map();
  for (const jwk of keys || []) {
    chaves.set(
      jwk.kid,
      await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]),
    );
  }
  certificados = { quando: Date.now(), chaves };
  return chaves;
}

function lerCookie(pedido, nome) {
  for (const parte of (pedido.headers.get("Cookie") || "").split(";")) {
    const [k, ...v] = parte.trim().split("=");
    if (k === nome) return v.join("=");
  }
  return null;
}

/** O e-mail de quem entrou, se o crachá do Access for válido; senão null. */
export async function quemEntrou(pedido, env, buscar = fetch) {
  if (!env.EQUIPE || !env.AUD) return null;
  const token = pedido.headers.get("Cf-Access-Jwt-Assertion") || lerCookie(pedido, "CF_Authorization");
  if (!token) return null;
  const partes = token.split(".");
  if (partes.length !== 3) return null;
  try {
    const cabecalho = JSON.parse(new TextDecoder().decode(base64url(partes[0])));
    const dados = JSON.parse(new TextDecoder().decode(base64url(partes[1])));
    if (cabecalho.alg !== "RS256") return null;
    const chave = (await chavesDaEquipe(env.EQUIPE, buscar)).get(cabecalho.kid);
    if (!chave) return null;
    const assinado = new TextEncoder().encode(`${partes[0]}.${partes[1]}`);
    const valido = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", chave, base64url(partes[2]), assinado);
    if (!valido) return null;
    const agora = Date.now() / 1000;
    const auds = Array.isArray(dados.aud) ? dados.aud : [dados.aud];
    if (!auds.includes(env.AUD)) return null;
    if (dados.iss !== `https://${env.EQUIPE}`) return null;
    if (typeof dados.exp !== "number" || dados.exp < agora) return null;
    if (env.EMAIL && (dados.email || "").toLowerCase() !== env.EMAIL.toLowerCase()) return null;
    return dados.email || "ok";
  } catch {
    return null;
  }
}

const SEM_PROTECAO = `<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tradutor</title>
<body style="font-family:system-ui;background:#fff7f2;color:#4a3b3b;display:grid;place-items:center;min-height:90vh;margin:0">
<div style="max-width:28rem;padding:1.5rem;text-align:center"><h1 style="font-size:1.3rem">Este site está trancado ♡</h1>
<p>Para abrir, entre pelo endereço do site e faça o login com o código que chega no seu e-mail.</p>
<p style="opacity:.7;font-size:.9rem">Se você é a dona e acabou de criar o site, falta ligar a proteção
(Cloudflare Access): veja o passo a passo nas Configurações do app, no computador.</p></div></body></html>`;

function json(dados, status = 200) {
  return new Response(JSON.stringify(dados), { status, headers: JSON_HEADERS });
}

async function doBalde(env, chave, cabecalhos = {}) {
  const objeto = await env.BALDE.get(chave);
  if (!objeto) return null;
  const headers = new Headers(cabecalhos);
  if (!headers.has("Content-Type")) objeto.writeHttpMetadata(headers);
  headers.set("ETag", objeto.httpEtag);
  return new Response(objeto.body, { headers });
}

async function dadoJson(env, chave, naoAchou) {
  const resposta = await doBalde(env, chave, JSON_HEADERS);
  return resposta || json({ detail: naoAchou }, 404);
}

export default {
  async fetch(pedido, env) {
    const url = new URL(pedido.url);
    const caminho = url.pathname;

    if (!(await quemEntrou(pedido, env))) {
      if (caminho.startsWith("/api/")) return json({ detail: "Faça o login de novo.", codigo: "login" }, 401);
      return new Response(SEM_PROTECAO, { status: 403, headers: { "Content-Type": "text/html; charset=utf-8" } });
    }

    if (caminho.startsWith("/api/")) {
      if (pedido.method !== "GET") {
        return json({ detail: "No site da internet dá só para ler. Para mudar algo, use o app no computador.", codigo: "nuvem" }, 403);
      }
      if (caminho === "/api/modo") return json({ nuvem: true });
      if (caminho === "/api/health") return json({ status: "ok" });
      if (caminho === "/api/obras") return (await doBalde(env, "dados/obras.json", JSON_HEADERS)) || json([]);
      let achado = caminho.match(/^\/api\/obras\/(\d+)$/);
      if (achado) return dadoJson(env, `dados/obra-${achado[1]}.json`, "Obra não encontrada.");
      achado = caminho.match(/^\/api\/capitulos\/(\d+)$/);
      if (achado) return dadoJson(env, `dados/capitulo-${achado[1]}.json`, "Capítulo não encontrado.");
      return json({ detail: "No site da internet dá só para ler. Para isso, use o app no computador.", codigo: "nuvem" }, 403);
    }

    if (caminho.startsWith("/img/")) {
      const resposta = await doBalde(env, caminho.slice(1), { "Cache-Control": "private, max-age=31536000, immutable" });
      return resposta || new Response("", { status: 404 });
    }

    // A interface: arquivos de site/; qualquer tela (/obras/3…) é o index.html.
    if (caminho.startsWith("/assets/")) {
      const resposta = await doBalde(env, `site${caminho}`, { "Cache-Control": "private, max-age=31536000, immutable" });
      if (resposta) return resposta;
    } else if (caminho !== "/" && /\.[a-z0-9]+$/i.test(caminho)) {
      const resposta = await doBalde(env, `site${caminho}`, { "Cache-Control": "private, max-age=3600" });
      if (resposta) return resposta;
    }
    const inicio = await doBalde(env, "site/index.html", { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache" });
    return inicio || new Response("O site ainda está sendo preparado. Volte em alguns minutos.", { status: 503 });
  },
};
