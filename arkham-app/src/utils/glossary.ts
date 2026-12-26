export interface GlossaryEntry {
  id: string;
  category: 'trait' | 'class' | 'type' | 'keyword' | 'action' | 'icon';
  texts: Record<string, string>;
}

export function canonical(text: string) {
  return text.trim().normalize('NFKC').toLowerCase();
}

export function mergeGlossary(base: GlossaryEntry[], overrides: GlossaryEntry[]) {
  const byId = new Map(base.map(entry => [entry.id, entry]));
  for (const entry of overrides) {
    byId.set(entry.id, { ...entry, texts: { ...byId.get(entry.id)?.texts, ...entry.texts } });
  }
  return [...byId.values()];
}

export function filterGlossary(entries: GlossaryEntry[], query: string, category: string, language: string, missing: boolean) {
  const search = searchText(query);
  return entries.filter(entry => {
    if (category && entry.category !== category) return false;
    if (missing && entry.texts[language]) return false;
    if (!search) return true;
    const texts = language ? [entry.texts[language] || ''] : Object.values(entry.texts);
    return [entry.id, ...texts].some(value => searchText(value).includes(search));
  });
}

// Report collisions introduced by this change, while allowing existing ambiguous entries.
export function glossaryConflict(before: GlossaryEntry[], after: GlossaryEntry[], changed: GlossaryEntry[]) {
  const previous = new Map(before.map(entry => [entry.id, entry]));
  const index = new Map<string, string>();
  for (const entry of after) {
    for (const [language, text] of Object.entries(entry.texts)) {
      const key = JSON.stringify([entry.category, language, canonical(text)]);
      const other = index.get(key);
      if (other && other !== entry.id) {
        const old = previous.get(other)?.texts[language];
        const current = previous.get(entry.id)?.texts[language];
        if (changed.some(item => item.id === other || item.id === entry.id) &&
            (!old || !current || canonical(old) !== canonical(current))) {
          return { language, text, ids: [other, entry.id] };
        }
      }
      index.set(key, entry.id);
    }
  }
}

export function searchText(text: string) {
  return canonical(text).normalize('NFD').replace(/\p{M}/gu, '').replace(/ł/g, 'l');
}

// Match any source language but always insert a term in the current card's language.
export function suggestTraits(
  entries: GlossaryEntry[], query: string, language: string, excluded: string[] = [],
) {
  const search = searchText(query);
  if (!search) return [];
  const used = new Set(excluded.map(canonical));
  const matches: { text: string; hint: string; score: number }[] = [];
  for (const entry of entries) {
    const text = entry.texts[language];
    if (entry.category !== 'trait' || !text || used.has(canonical(text))) continue;
    let score = Infinity;
    let hint = '';
    for (const value of Object.values(entry.texts)) {
      const term = searchText(value);
      if (!term.includes(search)) continue;
      const rank = term === search ? 0 : term.startsWith(search) ? 2 : 4;
      const current = rank + Number(text !== value);
      if (current < score) {
        score = current;
        hint = text !== value ? value : '';
      }
    }
    if (!Number.isFinite(score)) continue;
    if (!hint) hint = [entry.texts.en, entry.texts.zh].find(value => value && value !== text) || '';
    matches.push({ text, hint, score });
  }
  matches.sort((a, b) => a.score - b.score || a.text.length - b.text.length);
  return matches.filter(({ text }) => {
    const key = canonical(text);
    if (used.has(key)) return false;
    used.add(key);
    return true;
  }).slice(0, 6);
}

// Bulk translation is deliberately stricter than autocomplete. Different translations
// for one source term need a human choice, and existing translations must survive.
export function missingTraitTranslations(
  entries: GlossaryEntry[], traits: string[], source: string, target: string, current: Record<string, string>,
) {
  const changes: Record<string, string> = {};
  if (!source || !target || source === target) return changes;
  for (const trait of traits) {
    const key = 'trait:' + trait;
    if (current[key]?.trim()) continue;
    const name = canonical(trait);
    const matches = entries.filter(entry => entry.category === 'trait' && entry.texts[source]
      && canonical(entry.texts[source]) === name);
    const translations = new Set(matches.map(entry => entry.texts[target]));
    if (translations.size === 1 && matches[0].texts[target]) changes[key] = matches[0].texts[target];
  }
  return changes;
}
