/**
 * Demo answers for Instagram > Shoot days (owner, 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, 3.4), in the
 * shapes the server sends (backend instagram/shoot_days.py). A simplified copy of its rules on the demo's made-up posts,
 * on one page; the real rules (and their tests) are the server's.
 */
import { clone } from '../util.js';
import { scriptPart } from './instagramScript.js';

const NEAR_DAYS = 7;
const stepOf = (p, step) => p.steps.find((s) => s.step === step);
const open = (p, step) => stepOf(p, step).state === 'todo';
const once = (lines) => [...new Set(lines.filter(Boolean))];
const daysApart = (a, b) => Math.abs(Date.parse(a) - Date.parse(b)) / 86400000;

/** Every post waiting to be filmed, with what the page shows of it, the first shoot day first. */
function shoots(ig, mine) {
  return ig.posts.filter((p) => !p.archived && mine(p) && open(p, 'shoot')).map((p) => {
    const { plan, state, good_at: good, form } = scriptPart(ig, p);
    const waits = open(p, 'script');
    const next = ['editing', 'verification', 'post'].find((s) => open(p, s));
    const why = waits && plan && state === 'ready' && !good ? 'Its script is not read yet: open the post and press Good to shoot.'
      : waits ? 'Its script is not done yet.' : '';
    return { plan, form, p, shown: { post_id: p.id, brand: p.brand, title: p.title, format: p.format, place: p.place ?? '', due_on: stepOf(p, 'shoot').due_on,
      publish_day: p.publish_day, version: p.version, owner_id: stepOf(p, 'shoot').owner_id, not_ready: why, script_due: waits ? stepOf(p, 'script').due_on : null,
      shots: plan ? { name: form.row_name, count: plan.rows.length, seconds: plan.length } : null,
      next_step: next ? { label: next === 'post' ? 'Post' : next[0].toUpperCase() + next.slice(1), due_on: stepOf(p, next).due_on } : null } };
  }).sort((a, b) => a.shown.due_on.localeCompare(b.shown.due_on));
}

function card(day, some, lists) {
  const before = (key) => once(some.map((s) => s.plan?.before[key]));
  const titles = (s) => (s.plan ? s.plan.rows.flatMap((r) => r.products) : s.p.products).map((x) => x.title);
  const order = [...lists.place.map((p) => p.key), ''];
  return { day, ready: { stores: once(some.map((s) => s.p.brand)).map((brand) => {
    const theirs = some.filter((s) => s.p.brand === brand);
    return { brand, products: once(theirs.flatMap(titles)), sizes: once(theirs.map((s) => s.plan?.before.sizes)) };
  }), props: once(some.map((s) => s.plan?.before.props ?? s.p.props)), people: before('people'), times: before('time_of_day') },
  places: order.map((place) => ({ place, shoots: some.filter((s) => s.shown.place === place).map((s) => s.shown) })).filter((p) => p.shoots.length) };
}

export function shootDaysPage(ig, frame, mine, until) {
  const all = shoots(ig, mine);
  const late = all.filter((s) => s.shown.due_on < frame.today).map((s) => s.shown);
  const coming = all.filter((s) => s.shown.due_on >= frame.today && s.shown.due_on <= until);
  const offers = frame.lists.place.map(({ key }) => coming.filter((s) => s.shown.place === key).map((s) => s.shown))
    .map((there) => there.filter((s) => daysApart(s.due_on, there[0].due_on) <= NEAR_DAYS))
    .filter((near) => near.some((s) => s.due_on !== near[0].due_on) && near.every((s) => !s.script_due || s.script_due <= near[0].due_on))
    .map((near) => ({ place: near[0].place, day: near[0].due_on, shoots: near }));
  const days = once(coming.map((s) => s.shown.due_on)).map((day) => card(day, coming.filter((s) => s.shown.due_on === day), frame.lists));
  return clone({ ...frame, until, total: coming.length, late, late_total: late.length, offers, days, page: 0, pages: 1 });
}

export function shootDayPaper(ig, frame, mine, day) {
  const some = shoots(ig, mine).filter((s) => s.shown.due_on === day);
  const posts = some.map((s) => ({ ...s.shown, script: s.plan ? { plan: s.plan, form: s.form } : null, words: s.plan ? {} : { hook: s.p.hook, script: s.p.script, props: s.p.props } }));
  return clone({ ...card(day, some, frame.lists), posts });
}

/** Give the ticked posts the day; a post somebody changed meanwhile stays and is named. */
export function moveShoots(ig, { day, posts }) {
  const tried = posts.map(({ post_id: id, version }) => {
    const p = ig.posts.find((x) => x.id === id);
    if (p.version !== version) return { post_id: id, title: p.title, why: 'This post was changed by someone else a moment ago: reload to see it, then try again.' };
    Object.assign(stepOf(p, 'shoot'), { due_on: day, due_by_hand: true });
    p.version += 1;
    return null;
  });
  const stayed = tried.filter(Boolean);
  return { day, moved: posts.length - stayed.length, not_moved: stayed };
}
