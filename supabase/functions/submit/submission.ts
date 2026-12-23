// Réception d'un résultat : qui l'a produit, et est-il intact ?
//
// On ne fait confiance à rien de ce que dit le corps de la requête. Le jeton signé par GitHub
// prouve quel workflow a tourné, pour quel dépôt, et sur quelle machine. Son audience contient
// l'empreinte du résultat, donc un jeton volé ne permet pas d'envoyer autre chose.

import { createRemoteJWKSet, jwtVerify, type JWTVerifyGetKey } from "jose";

export const ISSUER = "https://token.actions.githubusercontent.com";
export const MAX_BYTES = 200_000;
const WORKFLOW = /^Benjamin15\/faultboard\/\.github\/workflows\/bench\.yml@refs\/tags\/v\d+(\.\d+)*$/;
const githubKeys = createRemoteJWKSet(new URL(`${ISSUER}/.well-known/jwks`));

/** Résultat refusé. Le message est renvoyé tel quel à l'auteur. */
export class Rejected extends Error {}

export interface Source {
  repository: string;
  repository_id: number;
  sha: string;
  run_url: string;
}

export interface Result {
  schema: number;
  category: { id: string };
  tech: Record<string, string>;
  complete: boolean;
  suspect: boolean;
  scenarios: { id: string }[];
}

async function fingerprint(body: Uint8Array<ArrayBuffer>): Promise<string> {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", body));
  return Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Vérifie le jeton et renvoie la provenance du résultat. */
export async function verify(
  token: string,
  body: Uint8Array<ArrayBuffer>,
  keys: JWTVerifyGetKey = githubKeys,
): Promise<Source> {
  let claims;
  try {
    ({ payload: claims } = await jwtVerify(token, keys, {
      algorithms: ["RS256"],
      issuer: ISSUER,
      audience: `faultboard:${await fingerprint(body)}`,
      requiredClaims: ["exp", "iat"],
    }));
  } catch (error) {
    throw new Rejected(`jeton GitHub refusé : ${error instanceof Error ? error.message : error}`);
  }

  if (!WORKFLOW.test(String(claims.job_workflow_ref))) {
    throw new Rejected("le résultat ne vient pas du workflow officiel de faultboard");
  }
  if (claims.runner_environment !== "github-hosted") {
    throw new Rejected("le test doit tourner sur une machine de GitHub, pas sur la tienne");
  }
  if (claims.repository_visibility !== "public") {
    throw new Rejected("le dépôt doit être public pour que chacun puisse vérifier l'adaptateur");
  }
  return {
    repository: String(claims.repository),
    repository_id: Number(claims.repository_id),
    sha: String(claims.sha),
    run_url: `https://github.com/${claims.repository}/actions/runs/${claims.run_id}`,
  };
}

/** Contrôle les champs que l'auteur peut influencer. */
export function parse(body: Uint8Array): Result {
  if (body.length > MAX_BYTES) throw new Rejected("résultat trop volumineux");
  let result: Result;
  try {
    result = JSON.parse(new TextDecoder().decode(body));
    const { category, tech, scenarios } = result;
    const slug = /^[a-z0-9][a-z0-9-]{1,48}$/;
    const texts = ["name", "version", "url", "profile", "notes", "guarantee"];
    const valid = result.schema === 1 &&
      slug.test(category.id) && slug.test(tech.id) &&
      texts.every((key) => typeof tech[key] === "string" && tech[key].length <= 300) &&
      tech.url.startsWith("https://") &&
      Array.isArray(scenarios) && scenarios.length > 0 && scenarios.every(({ id }) => slug.test(id));
    if (!valid) throw new Error("champ invalide");
  } catch {
    throw new Rejected("résultat incomplet ou mal formé");
  }
  if (result.complete !== true) throw new Rejected("résultat partiel : lance tous les scénarios");
  if (result.suspect !== false) {
    throw new Rejected("du travail a abouti pendant que le service était injoignable");
  }
  return result;
}
