/**
 * Analizador ligero client-side exclusivamente para la vista previa de la landing (`LiveDemo`).
 * El Playground (`/playground`) y el Dashboard (`/dashboard`) operan contra la API real `privacy-proxy/`.
 */

import { ENTITY_COLORS } from "@/lib/entities";

export { ENTITY_COLORS };

export type EntityInfo = {
  token: string;
  entity_type: string;
  score: number;
  occurrences: number;
  length: number;
};

export type AnalyzedHit = {
  start: number;
  end: number;
  type: string;
  score: number;
  value: string;
  token: string;
};

export const ENTITY_TYPES = Object.keys(ENTITY_COLORS);

// ---------------------------------------------------------------------------
// Validadores con dígito de control (idénticos a app/recognizers/validators.py)
// ---------------------------------------------------------------------------

const DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE";
const NIE_PREFIXES: Record<string, number> = { X: 0, Y: 1, Z: 2 };
const CIF_CONTROL_LETTERS = "JABCDEFGHI";
const CIF_NUMBER_ONLY = new Set(["A", "B", "E", "H"]);
const CIF_LETTER_ONLY = new Set(["N", "P", "Q", "R", "S", "W"]);
const CCC_WEIGHTS = [1, 2, 4, 8, 5, 10, 9, 7, 3, 6];

const DNI_RE = /^\d{8}[A-HJ-NP-TV-Z]$/;
const NIE_RE = /^[XYZ]\d{7}[A-HJ-NP-TV-Z]$/;
const CIF_RE = /^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$/;
const IBAN_RE = /^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/;

const IBAN_LENGTHS: Record<string, number> = {
  AD: 12, AE: 19, AT: 20, BE: 16, BG: 22, CH: 21, CY: 28, CZ: 24, DE: 22,
  DK: 18, DO: 28, EE: 20, ES: 24, FI: 18, FR: 27, GB: 22, GR: 27, HR: 21,
  HU: 28, IE: 22, IS: 26, IT: 27, LI: 21, LT: 20, LU: 20, LV: 21, MT: 31,
  NL: 18, NO: 15, PL: 28, PT: 25, RO: 24, SE: 24, SI: 19, SK: 24, SM: 27,
  TR: 26,
};

export function validateDni(value: string): boolean {
  const v = value.trim().toUpperCase();
  if (!DNI_RE.test(v)) return false;
  return v[8] === DNI_LETTERS[parseInt(v.slice(0, 8), 10) % 23];
}

export function validateNie(value: string): boolean {
  const v = value.trim().toUpperCase();
  if (!NIE_RE.test(v)) return false;
  const number = String(NIE_PREFIXES[v[0]]) + v.slice(1, 8);
  return v[8] === DNI_LETTERS[parseInt(number, 10) % 23];
}

export function validateCif(value: string): boolean {
  const v = value.trim().toUpperCase().replace(/[-.\s]/g, "");
  if (!CIF_RE.test(v)) return false;
  const kind = v[0];
  const digits = v.slice(1, 8);
  const control = v[8];
  let total = 0;
  for (let i = 0; i < 7; i++) {
    let n = parseInt(digits[i], 10);
    if ((i + 1) % 2 === 1) {
      n *= 2;
      n = Math.floor(n / 10) + (n % 10);
    }
    total += n;
  }
  const index = (10 - (total % 10)) % 10;
  const controlDigit = String(index);
  const controlLetter = CIF_CONTROL_LETTERS[index];
  if (CIF_NUMBER_ONLY.has(kind)) return control === controlDigit;
  if (CIF_LETTER_ONLY.has(kind)) return control === controlLetter;
  return control === controlDigit || control === controlLetter;
}

export function normalizeIban(value: string): string {
  return value.replace(/\s+/g, "").toUpperCase();
}

export function validateIban(value: string): boolean {
  const v = normalizeIban(value);
  if (!IBAN_RE.test(v)) return false;
  const expected = IBAN_LENGTHS[v.slice(0, 2)];
  if (expected !== undefined && v.length !== expected) return false;
  const rearranged = v.slice(4) + v.slice(0, 4);
  let rem = 0;
  for (const ch of rearranged) {
    const code = ch.charCodeAt(0);
    const digits = code >= 65 && code <= 90 ? String(code - 55) : ch;
    for (const d of digits) rem = (rem * 10 + (d.charCodeAt(0) - 48)) % 97;
  }
  return rem === 1;
}

/** CCC española: 20 dígitos con doble control mod-11 (entidad+oficina / cuenta). */
export function validateCcc(value: string): boolean {
  const v = value.replace(/[\s-]/g, "");
  if (!/^\d{20}$/.test(v)) return false;
  const control = (digits10: string): number => {
    let sum = 0;
    for (let i = 0; i < 10; i++) sum += parseInt(digits10[i], 10) * CCC_WEIGHTS[i];
    let result = 11 - (sum % 11);
    if (result === 10) result = 1;
    else if (result === 11) result = 0;
    return result;
  };
  return (
    control("00" + v.slice(0, 8)) === parseInt(v[8], 10) &&
    control(v.slice(10, 20)) === parseInt(v[9], 10)
  );
}

export function luhnOk(number: string): boolean {
  let total = 0;
  let alternate = false;
  for (let i = number.length - 1; i >= 0; i--) {
    let digit = number.charCodeAt(i) - 48;
    if (alternate) {
      digit *= 2;
      if (digit > 9) digit -= 9;
    }
    total += digit;
    alternate = !alternate;
  }
  return total % 10 === 0;
}

export function validateIp(value: string): boolean {
  const parts = value.split(".");
  if (parts.length !== 4) return false;
  return parts.every((part) => /^\d{1,3}$/.test(part) && parseInt(part, 10) <= 255);
}

// ---------------------------------------------------------------------------
// Detección
// ---------------------------------------------------------------------------

type Hit = { start: number; end: number; type: string; score: number; value: string };

const DNI_SPAN = /(?<![\w])[1-9]\d{7}[A-HJ-NP-TV-Z](?![\w])/g;
const NIE_SPAN = /(?<![\w])[XYZ]\d{7}[A-HJ-NP-TV-Z](?![\w])/g;
const CIF_SPAN = /(?<![\w])[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J](?![\w])/g;
const IBAN_SPAN =
  /(?<![\w])[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?(?![\w])/g;
const CCC_SPAN = /(?<!\d)\d{4}(?:[\s-]\d{4}[\s-]\d{2}[\s-]\d{10}|\d{4}\d{2}\d{10})(?!\d)/g;
const ES_PHONE = /(?<!\d)(?:(?:\+|00)34[\s.-]?)?[5-9]\d{2}(?:[\s.-]?\d{3}){2}(?!\d)/g;
const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
const CARD = /(?<!\d)(?:\d[ -]?){13,19}\d(?!\d)/g;
const IP_SPAN = /\b(?:\d{1,3}\.){3}\d{1,3}\b/g;
const URL_SPAN = /https?:\/\/[^\s<>"')\]]+/g;

// --- PERSON (heurística ligera estilo NER) ---
const CAP = "[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+";
const PERSON_TITLE_RE = new RegExp(
  `\\b(?:Don|Doña|Dr\\.?|Dra\\.?|Sr\\.?|Sra\\.?|Srta\\.?|D\\.|Dª\\.?)\\s+(${CAP}(?:\\s+(?:de los|de las|de|del|la|las|los)\\s+${CAP}|\\s+${CAP}){0,2})`,
  "g",
);
const PERSON_PLAIN_RE = new RegExp(
  `\\b${CAP}(?:\\s+(?:de los|de las|de|del|la|las|los)\\s+${CAP}|\\s+${CAP}){1,2}\\b`,
  "g",
);

const FIRST_NAMES = new Set([
  "Juan", "María", "Maria", "José", "Jose", "Ana", "Carmen", "Manuel", "Francisco",
  "Antonio", "Dolores", "Rosa", "Pilar", "Javier", "Fernando", "Isabel", "Carlos",
  "Luis", "Miguel", "Ángel", "Angel", "Alejandro", "Pablo", "Sergio", "Jorge",
  "Raúl", "Raul", "Álvaro", "Alvaro", "Enrique", "Marta", "Cristina", "Laura",
  "Lucía", "Lucia", "Sofía", "Sofia", "Paula", "Daniela", "Valentina", "Alba",
  "Carla", "Julia", "Claudia", "Andrea", "Marina", "Natalia", "Sara", "Elena",
  "Raquel", "Patricia", "Beatriz", "Jesús", "Jesus", "Tomás", "Tomas", "Óscar",
  "Oscar", "Mónica", "Monica", "Inés", "Ines", "Rocío", "Rocio", "Belén", "Belen",
  "Pedro", "Andrés", "Andres", "Guillermo", "Ricardo", "Eduardo", "Roberto",
  "Alberto", "Ramón", "Ramon", "Vicente", "Salvador", "Joaquín", "Joaquin",
  "Ignacio", "Emilio", "Arturo", "Hugo", "Gabriel", "Daniel", "Adrián", "Adrian",
  "Rubén", "Ruben", "Iván", "Ivan", "Mario", "Óliver", "Oliver", "Lucas",
  "Héctor", "Hector", "Diego", "Víctor", "Victor", "Samuel", "Benjamín",
  "Benjamín", "Leonardo", "Mateo", "Marcos", "Thiago", "Cayetana", "Almudena",
  "Esperanza", "Mercedes", "Concepción", "Concepcion", "Encarnación", "Montse",
  "Montserrat", "Nuria", "Gemma", "Lorena", "Tamara", "Vanessa", "Jessica",
  "Jennifer", "Karen", "Johanna",
]);

// --- LOCATION (ciudades/provincias/países frecuentes) ---
const LOCATIONS = [
  "Las Palmas de Gran Canaria", "Santa Cruz de Tenerife", "Santa Coloma de Gramenet",
  "Alcalá de Henares", "Palma de Mallorca", "Jerez de la Frontera", "Castellón de la Plana",
  "Torrejón de Ardoz", "San Sebastián", "A Coruña", "Estados Unidos", "Reino Unido",
  "Vitoria-Gasteiz", "Dos Hermanas", "Países Bajos", "Barcelona", "Valencia", "Sevilla",
  "Zaragoza", "Málaga", "Murcia", "Bilbao", "Alicante", "Córdoba", "Valladolid", "Vigo",
  "Gijón", "Granada", "Elche", "Oviedo", "Badalona", "Cartagena", "Terrassa", "Sabadell",
  "Móstoles", "Pamplona", "Almería", "Fuenlabrada", "Leganés", "Donostia", "Burgos",
  "Santander", "Getafe", "Alcorcón", "Logroño", "Badajoz", "Salamanca", "Huelva", "Lleida",
  "Marbella", "Tarragona", "León", "Cádiz", "Manresa", "Mataró", "Albacete", "Algeciras",
  "Toledo", "Cáceres", "Mérida", "Jaén", "Cuenca", "Guadalajara", "Ávila", "Segovia",
  "Soria", "Teruel", "Huesca", "Ciudad Real", "Madrid", "España", "Francia", "Alemania",
  "Italia", "Portugal", "México", "Argentina", "Colombia", "Chile", "Perú", "Brasil",
  "Canadá", "Bélgica", "Suiza", "Austria", "Polonia", "Rumanía",
];
const LOCATION_RE = new RegExp(
  `\\b(${[...LOCATIONS]
    .sort((a, b) => b.length - a.length)
    .map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("|")})\\b`,
  "g",
);

const LABELS: Record<string, string> = {
  ES_DNI: "DNI",
  ES_NIE: "NIE",
  ES_CIF: "CIF",
  EU_IBAN: "IBAN",
  ES_CCC: "CCC",
  PERSON: "PERSON",
  LOCATION: "LOC",
  EMAIL: "EMAIL",
  ES_PHONE: "PHONE",
  CREDIT_CARD: "CARD",
  IP_ADDRESS: "IP",
  URL: "URL",
};

const COMPACT_TYPES = new Set(["EU_IBAN", "ES_CCC", "ES_PHONE", "CREDIT_CARD"]);

function collect(
  text: string,
  regex: RegExp,
  type: string,
  score: number,
  valid?: (value: string) => boolean,
): Hit[] {
  const hits: Hit[] = [];
  for (const match of text.matchAll(regex)) {
    const value = match[0];
    const start = match.index ?? 0;
    if (valid && !valid(value)) continue;
    hits.push({ start, end: start + value.length, type, score, value });
  }
  return hits;
}

function collectTitlePersons(text: string): Hit[] {
  const hits: Hit[] = [];
  for (const match of text.matchAll(PERSON_TITLE_RE)) {
    const name = match[1];
    const start = (match.index ?? 0) + match[0].indexOf(name);
    hits.push({ start, end: start + name.length, type: "PERSON", score: 0.9, value: name });
  }
  return hits;
}

function collectPlainPersons(text: string): Hit[] {
  const hits: Hit[] = [];
  for (const match of text.matchAll(PERSON_PLAIN_RE)) {
    const full = match[0];
    const first = full.split(" ")[0];
    if (!FIRST_NAMES.has(first)) continue;
    const start = match.index ?? 0;
    hits.push({ start, end: start + full.length, type: "PERSON", score: 0.8, value: full });
  }
  return hits;
}

function collectUrls(text: string): Hit[] {
  const hits: Hit[] = [];
  for (const match of text.matchAll(URL_SPAN)) {
    let value = match[0];
    const start = match.index ?? 0;
    while (/[.,;:!?]$/.test(value)) value = value.slice(0, -1);
    if (value.length <= "https://a.b".length) continue;
    hits.push({ start, end: start + value.length, type: "URL", score: 0.9, value });
  }
  return hits;
}

/**
 * Detecta entidades PII en el texto.
 * @param enabled Lista de tipos a detectar (por defecto: todos).
 */
export function detect(text: string, enabled?: string[]): Hit[] {
  const on = (type: string) => !enabled || enabled.length === 0 || enabled.includes(type);
  const hits: Hit[] = [];

  if (on("ES_DNI")) hits.push(...collect(text, DNI_SPAN, "ES_DNI", 0.99, validateDni));
  if (on("ES_NIE")) hits.push(...collect(text, NIE_SPAN, "ES_NIE", 0.99, validateNie));
  if (on("ES_CIF")) hits.push(...collect(text, CIF_SPAN, "ES_CIF", 0.99, validateCif));
  if (on("EU_IBAN")) hits.push(...collect(text, IBAN_SPAN, "EU_IBAN", 0.99, validateIban));
  if (on("ES_CCC")) hits.push(...collect(text, CCC_SPAN, "ES_CCC", 0.97, validateCcc));
  if (on("PERSON")) {
    hits.push(...collectTitlePersons(text), ...collectPlainPersons(text));
  }
  if (on("LOCATION")) hits.push(...collect(text, LOCATION_RE, "LOCATION", 0.8));
  if (on("ES_PHONE")) hits.push(...collect(text, ES_PHONE, "ES_PHONE", 0.85));
  if (on("EMAIL")) hits.push(...collect(text, EMAIL, "EMAIL", 0.95));
  if (on("IP_ADDRESS")) hits.push(...collect(text, IP_SPAN, "IP_ADDRESS", 0.9, validateIp));
  if (on("URL")) hits.push(...collectUrls(text));
  if (on("CREDIT_CARD")) {
    hits.push(
      ...collect(text, CARD, "CREDIT_CARD", 0.95, (v) => {
        const compact = v.replace(/[ -]/g, "");
        return compact.length >= 13 && compact.length <= 19 && luhnOk(compact);
      }),
    );
  }

  // Resolver solapes: empieza antes, gana score, luego span más largo.
  hits.sort((a, b) => a.start - b.start || b.score - a.score || b.end - a.start);
  const kept: Hit[] = [];
  let lastEnd = -1;
  for (const hit of hits) {
    if (hit.start >= lastEnd) {
      kept.push(hit);
      lastEnd = hit.end;
    }
  }
  return kept;
}

function normalizeValue(type: string, value: string): string {
  const collapsed = value.replace(/\s+/g, " ").trim();
  if (COMPACT_TYPES.has(type)) return collapsed.replace(/[\s\-().]/g, "").toUpperCase();
  return collapsed.toUpperCase();
}

// ---------------------------------------------------------------------------
// Análisis (sin crear sesión) — para resaltados en la vista previa
// ---------------------------------------------------------------------------

export type Analysis = {
  hits: AnalyzedHit[];
  entitiesFound: Record<string, EntityInfo>;
  map: Record<string, string>;
};

export function analyzeText(text: string, enabled?: string[]): Analysis {
  const hits = detect(text, enabled);
  const keyToToken = new Map<string, string>();
  const tokenToKey = new Map<string, string>();
  const counters = new Map<string, number>();
  const occurrences = new Map<string, number>();
  const firstValues = new Map<string, string>();
  const bestScores = new Map<string, number>();

  const sorted = [...hits].sort((a, b) => a.start - b.start);
  const analyzed: AnalyzedHit[] = [];

  for (const hit of sorted) {
    const normalized = normalizeValue(hit.type, hit.value);
    const key = `${hit.type}::${normalized}`;
    occurrences.set(key, (occurrences.get(key) ?? 0) + 1);
    bestScores.set(key, Math.max(bestScores.get(key) ?? 0, hit.score));
    if (!keyToToken.has(key)) {
      const label = LABELS[hit.type] ?? hit.type;
      const n = (counters.get(label) ?? 0) + 1;
      counters.set(label, n);
      const token = `[${label}_${n}]`;
      keyToToken.set(key, token);
      tokenToKey.set(token, key);
      firstValues.set(key, hit.value);
    }
    analyzed.push({ ...hit, token: keyToToken.get(key)! });
  }

  const entitiesFound: Record<string, EntityInfo> = {};
  for (const [token, key] of tokenToKey) {
    entitiesFound[token] = {
      token,
      entity_type: key.split("::")[0],
      score: Math.round((bestScores.get(key) ?? 0) * 1000) / 1000,
      occurrences: occurrences.get(key) ?? 1,
      length: (firstValues.get(key) ?? "").length,
    };
  }

  const map: Record<string, string> = {};
  for (const [token, key] of tokenToKey) map[token] = firstValues.get(key)!;

  return { hits: analyzed, entitiesFound, map };
}