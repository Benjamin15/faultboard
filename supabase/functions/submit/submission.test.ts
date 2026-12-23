import { createLocalJWKSet, exportJWK, generateKeyPair, SignJWT } from "jose";
import { ISSUER, parse, Rejected, verify } from "./submission.ts";

const encode = (value: unknown) => new TextEncoder().encode(JSON.stringify(value));
const { publicKey, privateKey } = await generateKeyPair("RS256");
const stranger = await generateKeyPair("RS256");
const keys = createLocalJWKSet({ keys: [{ ...await exportJWK(publicKey), alg: "RS256" }] });
const BODY = encode({ schema: 1 });

const digest = async (body: Uint8Array<ArrayBuffer>) =>
  Array.from(
    new Uint8Array(await crypto.subtle.digest("SHA-256", body)),
    (b) => b.toString(16).padStart(2, "0"),
  )
    .join("");

async function token(changes: Record<string, unknown> = {}, key = privateKey): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  return await new SignJWT({
    iss: ISSUER,
    aud: `faultboard:${await digest(BODY)}`,
    iat: now,
    exp: now + 300,
    job_workflow_ref: "Benjamin15/faultboard/.github/workflows/bench.yml@refs/tags/v1",
    runner_environment: "github-hosted",
    repository: "moi/ma-queue",
    repository_id: "42",
    repository_visibility: "public",
    sha: "abc",
    run_id: "7",
    ...changes,
  }).setProtectedHeader({ alg: "RS256" }).sign(key);
}

async function refuse(action: () => unknown, expected: string): Promise<void> {
  try {
    await action();
  } catch (error) {
    if (error instanceof Rejected && error.message.includes(expected)) return;
    throw error;
  }
  throw new Error(`aurait dû être refusé (${expected})`);
}

Deno.test("un résultat authentique est accepté", async () => {
  const source = await verify(await token(), BODY, keys);
  if (source.repository_id !== 42) throw new Error("mauvais dépôt");
  if (source.run_url !== "https://github.com/moi/ma-queue/actions/runs/7") throw new Error(source.run_url);
});

Deno.test("un résultat modifié après coup est refusé", async () => {
  const signed = await token();
  await refuse(() => verify(signed, encode({ schema: 1, kept: 5 }), keys), "token rejected");
});

Deno.test("un jeton signé par un autre est refusé", async () => {
  const signed = await token({}, stranger.privateKey);
  await refuse(() => verify(signed, BODY, keys), "token rejected");
});

const workflow = "/.github/workflows/bench.yml@refs/";
for (
  const [name, changes, expected] of [
    [
      "un autre workflow",
      { job_workflow_ref: `moi/ma-queue${workflow}tags/v1` },
      "official faultboard workflow",
    ],
    [
      "une branche non publiée",
      { job_workflow_ref: `Benjamin15/faultboard${workflow}heads/x` },
      "official faultboard workflow",
    ],
    ["aucun workflow partagé", { job_workflow_ref: undefined }, "official faultboard workflow"],
    ["une machine personnelle", { runner_environment: "self-hosted" }, "GitHub-hosted"],
    ["un dépôt privé", { repository_visibility: "private" }, "public"],
    ["un jeton expiré", { exp: 1 }, "token rejected"],
    ["un autre émetteur", { iss: "https://exemple.com" }, "token rejected"],
  ] as [string, Record<string, unknown>, string][]
) {
  Deno.test(`refusé : ${name}`, async () => {
    const signed = await token(changes);
    await refuse(() => verify(signed, BODY, keys), expected);
  });
}

const FIXTURE = JSON.parse(
  await Deno.readTextFile(new URL("../../../tests/fixtures/kv.json", import.meta.url)),
);
const result = (tech = {}, rest = {}) => ({ ...FIXTURE, tech: { ...FIXTURE.tech, ...tech }, ...rest });

Deno.test("un vrai résultat passe, quelle que soit sa catégorie", () => {
  const { category, tech } = parse(encode(result()));
  if (category.id !== "kv" || tech.id !== "redis-memoire") throw new Error(`${category.id}/${tech.id}`);
});

Deno.test("les textes d'un auteur peuvent n'exister que dans une langue", () => {
  parse(encode(result({ notes: "une seule langue", profile: { en: "only one" } })));
});

Deno.test("un résultat mal formé, partiel ou suspect est refusé", async () => {
  const bodies = [
    new TextEncoder().encode("pas du json"),
    encode([]),
    encode({}),
    encode(null),
    encode(result({ url: "javascript:alert(1)" })),
    encode(result({ id: "../x" })),
    encode(result({ notes: "x".repeat(301) })),
    encode(result({ notes: { fr: "x".repeat(301) } })),
    encode(result({ notes: { fr: 3 } })),
    encode(result({ notes: { html: "x" } })),
    encode(result({ notes: {} })),
    encode(result({ notes: null })),
    encode(result({ name: { fr: "x" } })),
    encode(result({}, { category: { id: "../x" } })),
    encode(result({}, { scenarios: [] })),
    encode(result({}, { scenarios: {} })),
  ];
  for (const body of bodies) await refuse(() => parse(body), "malformed");
  await refuse(() => parse(encode(result({}, { complete: false }))), "partial");
  await refuse(() => parse(encode(result({}, { suspect: true }))), "unreachable");
  await refuse(() => parse(new Uint8Array(200_001)), "too large");
});
