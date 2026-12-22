/**
 * Demo module: Learning from the team (GET /api/learning, server: services/learning.py). Synthetic lessons; NOTHING
 * calls Claude. "Look now" proposes one more sample lesson instead of a real run.
 *
 * Collection `db.learning`: { runs: { ridhi: run|null, cpc: run|null }, lessons: [{ id, brand_id, area, lesson, evidence,
 *   examples, status ('proposed'|'approved'|'rejected'|'retired'), replaces_id, decided_at, created_at, caution }] }
 */
import { BRAND_IDS } from '../brands.js';
import { DemoError, daysAgo, hoursAgo, nextId } from '../util.js';

const AREAS = { topics: 'Choosing topics', writing: 'Writing drafts', pictures: 'Pictures' };
const EVERY_DAYS = 7;
const SAMPLE = {
  ridhi: [
    ['approved', 'topics', 'Suggest care and styling guides for block printed bedding; the team passes over gift-list topics.', '6 care guides chosen, 4 gift lists passed over', 10],
    ['approved', 'writing', 'Open with the practical answer in the first paragraph; the team cut long history introductions.', 'Intro cut in 5 of 7 approved drafts', 5],
    ['approved', 'pictures', 'Show bedding in daylight bedrooms with plain walls; candle-lit scenes were remade.', '3 pictures remade, 6 kept', 9],
    ['proposed', 'topics', 'Prefer topics about sizes and fit (bedspread, tablecloth sizes); these brought the most search clicks.', 'Top 3 articles by clicks were size guides', 3],
    ['proposed', 'writing', 'Keep drafts between 900 and 1,200 words; longer drafts were shortened before approval.', '4 drafts cut by 300+ words', 4,
      "Flowmerce's own automatic changes were counted as the team's when this was suggested, so it may not be what your team wants."],
    ['rejected', 'pictures', 'Use only flat-lay product pictures.', '2 flat-lays kept', 2],
  ],
  cpc: [
    ['approved', 'topics', 'Suggest table-setting topics for holidays and dinner parties; outdoor and picnic topics were rejected.', '5 chosen, 3 rejected', 8],
    ['proposed', 'pictures', 'Show tablecloths on wooden tables set for a meal, not empty tables.', '4 empty-table pictures remade', 4],
  ],
};
const EXTRA = { area: 'writing', lesson: 'Add a short "How to wash it" section to every product-led draft; reviewers asked for it each time.', evidence: '3 change requests asked for washing steps', examples: 3 };

export function seed(db) {
  const lessons = [];
  for (const b of BRAND_IDS) {
    (SAMPLE[b] ?? []).forEach(([status, area, lesson, evidence, examples, caution = ''], i) => lessons.push({
      id: nextId(), brand_id: b, area, lesson, evidence, examples, status, replaces_id: null, caution,
      decided_at: status === 'proposed' ? null : daysAgo(6 - i * 0.5), created_at: daysAgo(14 - i),
    }));
  }
  const run = (h, proposed) => ({ id: nextId(), status: 'done', message: `${proposed} new lesson${proposed === 1 ? '' : 's'} to review.`, proposed, cost_usd: 0.38, started_at: hoursAgo(h), finished_at: hoursAgo(h - 0.02), since: daysAgo(7 + h / 24) });
  db.learning = { runs: { ridhi: run(30, 2), cpc: run(52, 1) }, lessons };
}

const nextRun = (r) => (r ? new Date(Date.parse(r.started_at) + EVERY_DAYS * 86400_000).toISOString() : new Date().toISOString());
const pick = (x) => ({ id: x.id, area: x.area, lesson: x.lesson, evidence: x.evidence, examples: x.examples, status: x.status, replaces_id: x.replaces_id, decided_at: x.decided_at, created_at: x.created_at, caution: x.caution ?? '' });

function overview(db, brands) {
  return {
    brands: brands.map((b) => {
      const mine = db.learning.lessons.filter((x) => x.brand_id === b).sort((a, c) => c.id - a.id);
      return { brand: b, lastRun: db.learning.runs[b] ?? null, nextRunAt: nextRun(db.learning.runs[b]),
        lessons: [...mine.filter((x) => ['proposed', 'approved'].includes(x.status)), ...mine.filter((x) => ['rejected', 'retired'].includes(x.status)).slice(0, 20)].map(pick) };
    }),
    everyDays: EVERY_DAYS, areas: AREAS,
  };
}

const brandOf = (v) => {
  if (!BRAND_IDS.includes(v)) throw new DemoError(400, 'Choose a brand.');
  return v;
};
const ALLOWED = { approve: ['proposed'], reject: ['proposed'], retire: ['approved'], restore: ['rejected', 'retired'] };

export const routes = [
  ['GET', '/learning', ({ query, db }) => overview(db, query.brand ? [brandOf(query.brand)] : BRAND_IDS)],
  ['POST', '/learning/run', ({ body, db }) => {
    const b = brandOf(body.brand);
    const run = { id: nextId(), status: 'done', message: '1 new lesson to review (demo: no Claude call).', proposed: 1, cost_usd: 0, started_at: new Date().toISOString(), finished_at: new Date().toISOString(), since: db.learning.runs[b]?.started_at ?? daysAgo(90) };
    db.learning.runs[b] = run;
    db.learning.lessons.push({ id: nextId(), brand_id: b, ...EXTRA, status: 'proposed', replaces_id: null, decided_at: null, created_at: run.started_at });
    return { run, ...overview(db, [b]) };
  }],
  ['POST', '/learning/lessons', ({ body, db }) => {
    const b = brandOf(body.brand);
    const lesson = String(body.lesson ?? '').trim();
    if (!AREAS[body.area]) throw new DemoError(400, 'Choose what the lesson is about.');
    if (lesson.length < 10) throw new DemoError(400, 'Write the lesson in a sentence.');
    const x = { id: nextId(), brand_id: b, area: body.area, lesson, evidence: 'Written by Demo Admin', examples: 0, status: 'approved', replaces_id: null, decided_at: new Date().toISOString(), created_at: new Date().toISOString() };
    db.learning.lessons.push(x);
    return pick(x);
  }],
  ['POST', '/learning/lessons/:id', ({ params, body, db }) => {
    const x = db.learning.lessons.find((l) => l.id === Number(params.id));
    if (!x) throw new DemoError(404, 'Lesson not found.');
    const d = body.decision;
    if (!ALLOWED[d]) throw new DemoError(400, 'Unknown decision.');
    if (!ALLOWED[d].includes(x.status)) throw new DemoError(409, `This lesson cannot be ${d === 'approve' ? 'approved' : d === 'reject' ? 'rejected' : d === 'retire' ? 'retired' : 'restored'} now.`);
    if (typeof body.lesson === 'string' && body.lesson.trim().length >= 10) x.lesson = body.lesson.trim();
    x.status = { approve: 'approved', reject: 'rejected', retire: 'retired', restore: 'proposed' }[d];
    x.decided_at = d === 'restore' ? null : new Date().toISOString();
    if (d === 'approve' && x.replaces_id) {
      const old = db.learning.lessons.find((l) => l.id === x.replaces_id && l.status === 'approved');
      if (old) old.status = 'retired';
    }
    return pick(x);
  }],
];
