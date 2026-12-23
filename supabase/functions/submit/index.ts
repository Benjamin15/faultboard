// POST /functions/v1/submit : reçoit un résultat envoyé par le workflow officiel.
//
// La vérification de JWT de Supabase est désactivée (voir supabase/config.toml), car l'en-tête
// Authorization contient un jeton GitHub, que `verify` contrôle lui-même.

import { MAX_BYTES, parse, Rejected, type Result, type Source, verify } from "./submission.ts";

/** Une ligne par dépôt, catégorie et techno : personne ne peut écraser celle d'un autre. */
async function save(result: Result, source: Source): Promise<void> {
  const secret = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS")!)["default"];
  const url = `${Deno.env.get("SUPABASE_URL")}/rest/v1/results?on_conflict=repository_id,category,tech_id`;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      apikey: secret,
      "Content-Type": "application/json",
      Prefer: "resolution=merge-duplicates,return=minimal",
    },
    body: JSON.stringify({
      repository_id: source.repository_id,
      category: result.category.id,
      tech_id: result.tech.id,
      result,
      source,
      submitted_at: new Date().toISOString(),
    }),
  });
  if (!response.ok) throw new Error(`base de données : ${response.status} ${await response.text()}`);
}

Deno.serve(async (request) => {
  if (request.method !== "POST") return Response.json({ error: "POST seulement" }, { status: 405 });
  try {
    if (Number(request.headers.get("Content-Length") ?? 0) > MAX_BYTES) {
      throw new Rejected("résultat trop volumineux");
    }
    const body = new Uint8Array(await request.arrayBuffer());
    const token = (request.headers.get("Authorization") ?? "").replace(/^Bearer /, "");
    const source = await verify(token, body);
    const result = parse(body);
    await save(result, source);
    return Response.json({ ok: true, tech: result.tech.id, repository: source.repository });
  } catch (error) {
    if (error instanceof Rejected) return Response.json({ error: error.message }, { status: 422 });
    console.error(error);
    return Response.json({ error: "erreur interne, réessaie plus tard" }, { status: 500 });
  }
});
