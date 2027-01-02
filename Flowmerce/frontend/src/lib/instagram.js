/**
 * Instagram (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): the plain helpers behind the Instagram pages, kept
 * out of the JSX so node tests can check them. The rules themselves (due dates, late, send back) are the server's
 * (backend modules/instagram/workflow.py); these only shape what it sends for the screen.
 */
import { fmtDay } from './format.js';

/** Where each work step is done: the sidebar page a step's day links to. The Post step opens the calendar. */
export const STEP_PAGE = { idea: 'ideas', script: 'scripting', shoot: 'shoot', editing: 'shoot', verification: 'verification', post: 'calendar' };
export const STEP_LABEL = { idea: 'Idea', script: 'Script', shoot: 'Shoot', editing: 'Editing', verification: 'Verification', post: 'Post' };
export const STATE_LABEL = { todo: 'To do', done: 'Done', skipped: 'Skipped' };
export const FLAG_TONE = { late: 'crit', soon: 'warn' };
export const FLAG_LABEL = { late: 'Late', soon: 'Due soon' };
/** The icon each format shows wherever a post is listed (owner, 21 Dec 2026; docs/plans/instagram-look.md). A format
 * the team added itself shows the plain picture. */
export const FORMAT_ICON = { reel: 'video', carousel: 'copy', image: 'image', story: 'story' };
export const PAGE_TABS = ['today', 'calendar', 'content', 'ideas', 'scripting', 'shoot', 'shoot-days', 'verification', 'sales', 'creators', 'collabs', 'gifts', 'lists'];
// Content (owner, 21 Dec 2026; docs/plans/instagram-content-board.md): with INSTAGRAM_CONTENT_PAGE on, the four work
// pages are the columns of one board, in the order the work goes.
export const CONTENT_COLUMNS = ['ideas', 'scripting', 'shoot', 'verification'];
// Every long Instagram list shows 15 rows a page (owner, 21 Dec 2026); the server's pages say their own size.
export const IG_ROWS = 15;

/** How many of this week's ideas show at once (owner, 22 Dec 2026): a store's whole week. */
export const ENGINE_ROWS = 8;

/** The line under "This week's ideas": how many wait, when they were read and how many the checks left out. */
export function engineStatus(engine) {
    if (engine.rewriting) return 'Writing one store\u2019s ideas again: about 3 minutes. You can leave this page.';
    if (engine.running) return 'Reading US trends and writing ideas now: about 10 minutes. You can leave this page.';
    if (engine.error && engine.ready) return 'The ideas were not written again. The reason is under Updates.';
    if (engine.error) return 'This week\u2019s read did not finish. The reason is under Updates.';
    if (!engine.ready && engine.cannot_read) return 'This week\u2019s read is waiting. The reason is under Updates.';
    if (!engine.ready) return 'Flowmerce reads US trends every Monday at 8:00, India time.';
    if (engine.studied === false && !engine.ideas.length) return 'No new ideas were needed this week. The reason is under Updates.';
    const waiting = engine.ideas.length;
    const left = engine.left_out ? ` \u00b7 ${engine.left_out} left out by the checks` : '';
    return `${waiting} to decide \u00b7 read ${fmtDay(engine.finished_at)}${left}`;
}

/** The month's focus (owner, 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, 3.1): what is filled in, each
 * [label, words]; nothing for a month nobody has set. */
export function focusFacts(focus) {
    const perWeek = focus.posts_a_week;
    return [
        ['What is coming', focus.coming],
        ['Products to push', focus.products.map((p) => p.title).join(' \u00b7 ')],
        ['Posts to film a week', perWeek === null || perWeek === undefined ? '' : String(perWeek)],
    ].filter(([, words]) => words);
}

/** Words without a product are not used: Flowmerce could show an older cloth as the new one. */
export function needsProducts(focus) {
    return Boolean(focus.coming.trim()) && !focus.products.length;
}

/** When a store's next ideas come and for which days, or why there are none. */
export function nextIdeas({ reading, days, why_not: whyNot }) {
    if (!days.length) return whyNot;
    const [first, last] = [days[0], days[days.length - 1]];
    return `The next ideas are written in the week of ${fmtDay(reading)}, for ${days.length} ${days.length === 1 ? 'day' : 'days'}: ${first === last ? fmtDay(first) : `${fmtDay(first)} to ${fmtDay(last)}`}.`;
}

/** The team's plan an idea rests on, by name; '' when it rests on none. It has no page to link to. */
export function planOf(sources) {
    return (sources ?? []).find((s) => s.kind === 'plan')?.title ?? '';
}

/** The page an address's ?tab= opens, and the Content column it stands for: an old work page's address opens Content
 * at that column while Content is on; Content's address opens Today while it is off; anything unknown opens Today. */
export function pageFor(asked, contentOn) {
    const tab = PAGE_TABS.includes(asked) ? asked : 'today';
    if (contentOn && CONTENT_COLUMNS.includes(tab)) return { tab: 'content', column: tab };
    if (!contentOn && tab === 'content') return { tab: 'today', column: '' };
    return { tab, column: '' };
}

/** The last page's number (from 0) of a list of `total` rows, `size` a page; 0 for an empty list. */
export function lastPage(total, size) {
    return Math.max(0, Math.ceil((total || 0) / (size || IG_ROWS)) - 1);
}

/** The address that opens a step where its work is done, with the post open on top: the browser's Back returns. */
export function stepHref(postId, step) {
    return `/instagram?tab=${STEP_PAGE[step] ?? 'calendar'}&post=${encodeURIComponent(postId)}`;
}

/** A list item's name (purposes, pillars, formats), or the key itself when the team has since removed it. */
export function labelOf(lists, kind, key) {
    if (!key) return '';
    return lists?.[kind]?.find((i) => i.key === key)?.label ?? key;
}

/** A Team member's name from their id; "Nobody yet" for a step without an owner. */
export function personName(people, id) {
    if (!id) return 'Nobody yet';
    return people?.find((p) => p.id === id)?.name || 'Someone no longer on the team';
}

/** The posts the calendar's filters keep. `step` keeps the posts whose step is still to do; `late` keeps the posts
 * at risk (a work step late). */
export function filterPosts(posts, { purpose = '', format = '', pillar = '', step = '', person = '', late = false, archived = false } = {}) {
    return (posts ?? []).filter((p) => (archived || !p.archived)
        && (!purpose || p.purpose === purpose)
        && (!format || p.format === format)
        && (!pillar || p.pillar === pillar)
        && (!step || (p.steps ?? []).some((s) => s.step === step && s.state === 'todo'))
        && (!person || (p.steps ?? []).some((s) => s.owner_id === person))
        && (!late || p.at_risk));
}

/**
 * What each day of the month grid shows: `posts` puts each post on its post date; `work` puts each open step on
 * the day it is due (done and skipped steps left out), so the team sees the scripting day of a post that goes out
 * later. In `work`, the step, person and "late only" filters pick steps, not whole posts: only that step, only that
 * person's, only late ones. Returns { 'YYYY-MM-DD': [entries] }, each entry { post, step } (step null for the post).
 */
export function dayEntries(posts, mode = 'posts', { step = '', person = '', late = false } = {}) {
    const out = {};
    const add = (day, entry) => { (out[day] ??= []).push(entry); };
    const shown = (s) => s.state === 'todo' && (!step || s.step === step) && (!person || s.owner_id === person) && (!late || s.flag === 'late');
    for (const post of posts ?? []) {
        if (mode !== 'work') { add(post.publish_day, { post, step: null }); continue; }
        for (const s of post.steps ?? []) if (shown(s)) add(s.due_on, { post, step: s });
    }
    return out;
}

/** How many of the month's posts have each purpose, in the team's list order, then any the list no longer has. */
export function purposeMix(mix, lists) {
    const known = (lists?.purpose ?? []).map((p) => ({ key: p.key, label: p.label, count: mix?.[p.key] ?? 0 }));
    const gone = Object.entries(mix ?? {}).filter(([k]) => !known.some((p) => p.key === k)).map(([key, count]) => ({ key, label: key, count }));
    return [...known, ...gone].filter((p) => p.count > 0);
}

/** The month's counts the calendar sheets keep (owner, 18 Dec 2026; sheet-gaps plan), from the server's month answer:
 * "Feed posts 21 (Reel 15 · Carousel 6 · Single image 0) · Story days 10". Every feed format on Lists is named, even at
 * 0; a format no longer on Lists is still counted under its key. Counts only: no targets. */
export function monthCountsLine(counts, lists) {
    const m = monthFormats(counts, lists);
    return `Feed posts ${m.feed} (${m.formats.map((f) => `${f.label} ${f.count}`).join(' · ')}) · Story days ${m.storyDays}`;
}

/** The month's counts as parts, for the line above and the new look's figures (owner, 21 Dec 2026): { formats: [{ key,
 * label, count }] (feed formats on Lists, then any no longer listed, under their key), feed, storyDays }. */
export function monthFormats(counts, lists) {
    const formats = counts?.formats ?? {};
    const listedFeed = (lists?.format ?? []).filter((f) => f.key !== STORY_FORMAT);
    const listed = listedFeed.map((f) => ({ key: f.key, label: f.label, count: formats[f.key] ?? 0 }));
    const others = Object.entries(formats).filter(([k]) => k !== STORY_FORMAT && !(lists?.format ?? []).some((f) => f.key === k))
        .map(([key, count]) => ({ key, label: key, count }));
    return { formats: [...listed, ...others], feed: counts?.feed ?? 0, storyDays: counts?.story_days ?? 0 };
}
export const STORY_FORMAT = 'story';

/** The organic-first line for one brand: "1 of 20 posts use AI-made media (5%)". */
export function aiLine(ai) {
    if (!ai?.posts) return 'No posts this month yet.';
    return `${ai.ai_posts} of ${ai.posts} post${ai.posts === 1 ? ' uses' : 's use'} AI-made media (${Math.round(ai.share * 1000) / 10}%)`;
}

/** The post's time in the store's own zone and in India, e.g. "10:00 New York · 20:30 India". */
export function postTimes(publishAt, storeZone, teamZone = 'Asia/Kolkata') {
    if (!publishAt) return '';
    const at = new Date(publishAt);
    const time = (zone) => at.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: zone });
    const place = (zone) => zone.split('/').pop().replace(/_/g, ' ');
    return `${time(storeZone)} ${place(storeZone)} · ${time(teamZone)} India`;
}

/** The post's date and time in its store's zone, as the edit form shows them ("2027-01-14", "10:00"). */
export function storeDateTime(publishAt, storeZone) {
    const at = new Date(publishAt);
    const part = (o) => at.toLocaleString('en-CA', { timeZone: storeZone, ...o });
    return { day: part({ year: 'numeric', month: '2-digit', day: '2-digit' }), time: part({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }) };
}

/** An id the page makes for a new post or idea, so the same click saved twice gives one record. */
export function newId() {
    return globalThis.crypto.randomUUID();
}

/** A list key made from a new item's name: lower case, a-z, 0-9 and _ only (the server's rule). */
export function keyFrom(label) {
    return String(label ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40);
}

/** One history line in words: "Script: Done", "Sent back to Script", "Changed caption, hook". */
export function historyText(h, people) {
    const c = h.change ?? {};
    if (c.created) return 'Put in the calendar';
    if (c.plan) return c.plan === 'good to shoot' ? 'Good to shoot' : `Shot plan: ${c.plan}`;
    if (c.pack) return `Final pack ${c.pack}`;
    if (c.link) return `${c.link}: link saved`;
    if (c.sent_back_to) return `Sent back to ${STEP_LABEL[c.sent_back_to] ?? c.sent_back_to}`;
    if (c.step) {
        const what = c.state ? STATE_LABEL[c.state] : c.owner_id !== undefined ? `given to ${personName(people, c.owner_id)}` : c.due_on ? `due ${fmtDay(c.due_on)}` : 'changed';
        return `${STEP_LABEL[c.step] ?? c.step}: ${what}`;
    }
    if (c.archived !== undefined && Object.keys(c).length === 1) return c.archived ? 'Archived' : 'Brought back';
    const fields = Object.keys(c).filter((k) => k !== 'publish_at').map((k) => FIELD_WORDS[k] ?? k.replace(/_/g, ' '));
    return `Changed ${fields.join(', ')}`;
}

/** Field names as the team says them, for history lines; the rest read as their name with spaces. */
const FIELD_WORDS = { publish_day: 'post date', read_warnings: 'warnings read', ai_media: 'AI media', ai_label_on: 'AI label',
    on_screen_text: 'on-screen text', instagram_url: 'Instagram link', cta: 'call to action', assets: 'footage links' };

/** A copy of an idea for "Copy": the same words as a new idea of the team's, its own id given when saved. */
export function ideaCopy(idea) {
    const { id, version, updated_at, created_by, updated_by, archived, ...words } = idea; // eslint-disable-line no-unused-vars
    return { ...words, title: `Copy of ${idea.title}`.slice(0, 300), source: 'team' };
}

/** "Footage and edit" links as the server takes them: both a name and an https:// address, blanks dropped. */
export function footageLinks(rows) {
    return (rows ?? []).map((r) => ({ label: r.label.trim(), url: r.url.trim() })).filter((r) => r.label || r.url);
}

/** A post's Story frames as the server takes them (owner, 18 Dec 2026; sheet-gaps plan): trimmed, blank frames left out. */
export function storyFramesToSend(frames) {
    return (frames ?? []).map((f) => ({ text: f.text.trim(), sticker: f.sticker.trim(), asset: f.asset.trim() }))
        .filter((f) => f.text || f.sticker || f.asset);
}

/** The fields of the form that differ from the stored post; the date and time travel together. */
export function changedFields(before, after) {
    const out = {};
    for (const k of Object.keys(after)) if (JSON.stringify(before[k]) !== JSON.stringify(after[k])) out[k] = after[k];
    if ('publish_day' in out || 'publish_time' in out) Object.assign(out, { publish_day: after.publish_day, publish_time: after.publish_time });
    return out;
}

/** A post's Best-sellers list (owner, 18 Dec 2026): the periods offered, and the address that answers one. */
export const BEST_SELLER_PERIODS = [['year', 'This year'], ['90', 'Last 90 days'], ['30', 'Last 30 days']];
export function bestSellersPath(brand, period) {
    return `/instagram/best-sellers?brand=${encodeURIComponent(brand)}&period=${encodeURIComponent(period)}`;
}

/** Weekly series (owner, 18 Dec 2026): Monday 1 ... Sunday 7, the brands whose week a page shows (the top bar's, or
 * both on All), a new series as the form starts it, and the question "Fill month" asks before it adds posts. */
export const WEEKDAY_NAMES = [[1, 'Monday'], [2, 'Tuesday'], [3, 'Wednesday'], [4, 'Thursday'], [5, 'Friday'], [6, 'Saturday'], [7, 'Sunday']];
export function seriesBrands(brand) {
    return brand === 'ridhi' || brand === 'cpc' ? [brand] : ['ridhi', 'cpc'];
}
export function newSeries(lists) {
    return { weekday: 1, name: '', format: lists?.format?.[0]?.key ?? 'reel', purpose: lists?.purpose?.[0]?.key ?? '', pillar: null, time: '12:00' };
}
/** What Fill month would do, from the server's count (`added`, `first_day`, `from_day`, `too_soon`). */
export function fillQuestion(answer, brandName, monthLabel) {
    if (!answer.from_day) return `No days are left to fill in ${monthLabel}: only days after today are filled.`;
    const soon = tooSoonLine(answer.too_soon);
    if (!answer.added) return `Nothing to add for ${brandName} in ${monthLabel}: every day left already has its weekly series.${soon}`;
    const posts = answer.added === 1 ? '1 post' : `${answer.added} posts`;
    return `Add ${posts} to ${monthLabel} for ${brandName}, from ${fmtDay(answer.first_day)}: one Idea-stage post per weekly series, titled with the series name. Days that already have the series keep their post.${soon}`;
}
function tooSoonLine(n) {
    if (!n) return '';
    const days = n === 1 ? '1 series day is' : `${n} series days are`;
    return ` ${days} left out: too soon for the format's lead times, so the post would be late the day it is made.`;
}
export function monthName(month) {
    return new Date(`${month}-15T12:00:00Z`).toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' });
}

// Who usually does each step, on Lists (owner, 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, 3.3).
/** Who can be chosen for a step on Lists: the people on the team now, and the one chosen before who has left it. */
export function peopleChoices(people, chosen) {
    const now = people.filter((p) => p.active).map((p) => ({ id: p.id, label: p.name }));
    if (!chosen || now.some((p) => p.id === chosen)) return now;
    const name = people.find((p) => p.id === chosen)?.name;
    return [...now, { id: chosen, label: !people.length ? 'Chosen before' : name ? `${name} (left the team)` : personName(people, chosen) }];
}
/** The steps whose usual person has left the team; none while the team list could not be read (empty). */
export function leftSteps(chosen, people) {
    if (!people.length) return [];
    return STAGE_ORDER.filter((s) => chosen[s] && !people.some((p) => p.active && p.id === chosen[s]));
}
/** A store's usual people with this step's person changed ('' = nobody). */
export function withStepPerson(chosen, step, person) {
    const { [step]: before, ...others } = chosen; // eslint-disable-line no-unused-vars
    return person ? { ...others, [step]: person } : others;
}
/** What "Give open steps" would do, from the server's count (`steps`, `posts`, `others`). */
export function openStepsQuestion({ steps, posts, others }) {
    const rest = others ? ` ${others} more open ${others === 1 ? 'step has' : 'steps have'} nobody, and nobody on the team is chosen for ${others === 1 ? 'it' : 'them'}.` : '';
    if (!steps) return `No open step is waiting for these people.${rest}`;
    return `${steps} open ${steps === 1 ? 'step' : 'steps'} of ${posts} ${posts === 1 ? 'post has' : 'posts have'} nobody. Give ${steps === 1 ? 'it' : 'them'} to the people who usually do ${steps === 1 ? 'it' : 'them'}? Steps that already have a person stay as they are.${rest}`;
}
/** Whether a new post would be made without the people chosen on Lists: the team list could not be read (empty). */
export function withoutPeople(page) {
    return !page.people?.length && Object.values(page.step_people ?? {}).some((chosen) => Object.keys(chosen).length > 0);
}

/*
 * The calmer post panel (owner, 18 Dec 2026; docs/plans/instagram-post-panel.md, phase A; behind INSTAGRAM_STAGE_PANEL).
 * A post opens on its current stage: the panel asks only for what that stage needs, and "Open full post" shows every
 * stage. These tables are the plan's sections 3.2 to 3.4 as plain data. The field lists come from the post as stored,
 * plus every field typed into since the panel opened, so a field never leaves the screen while someone types. Nothing
 * typed is ever hidden: a field a format leaves out is still drawn while it holds words.
 */
export const STAGE_ORDER = Object.keys(STEP_LABEL);
export const STAGE_LABEL = { ...STEP_LABEL, posted: 'Posted', finished: 'Finished', archived: 'Archived' };

/** What the panel asks for at each stage (plan 3.3). The Post stage asks for the post time, not the date. */
const PEEK_ASKS = {
    idea: ['title', 'publish_day', 'publish_time', 'format', 'purpose', 'pillar'],
    script: ['hook', 'script', 'on_screen_text', 'voiceover', 'caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames'],
    shoot: ['place', 'shot_list', 'props', 'assets', 'products'],
    editing: ['assets', 'edit_prompts', 'audio', 'alt_text', 'ai_media'],
    verification: [],
    post: ['publish_time', 'instagram_url'],
};
/** What the panel shows read only, as a short preview, when it holds words. */
const PEEK_READS = {
    idea: ['notes'], script: ['notes'], shoot: ['hook', 'script'], editing: ['shot_list', 'on_screen_text', 'story_frames'],
    verification: ['assets', 'caption', 'hashtags', 'cta', 'alt_text', 'pinned_comment', 'story_frames'],
    post: ['caption', 'hashtags', 'pinned_comment', 'story_frames'],
    posted: ['instagram_url'], finished: ['instagram_url'],
};
/** The full post's sections: every field once, in the stage where it is written. */
export const SECTION_FIELDS = {
    idea: ['title', 'publish_day', 'publish_time', 'format', 'purpose', 'pillar', 'products', 'notes'],
    script: ['hook', 'script', 'on_screen_text', 'voiceover', 'caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames'],
    shoot: ['place', 'shot_list', 'props', 'assets'],
    editing: ['edit_prompts', 'audio', 'alt_text', 'ai_media'],
    verification: [],
    post: ['instagram_url'],
};
/** Fields a format leaves out (plan 3.4). Instagram facts not yet checked (music on a carousel, alt text on a Story)
 * stay drawn. A format the team added itself leaves nothing out. */
export const FORMAT_LEAVES_OUT = {
    reel: [], carousel: ['voiceover'], story: ['script', 'voiceover', 'caption', 'hashtags', 'pinned_comment'], image: ['script', 'voiceover', 'audio'],
};
/** At Editing the panel asks for audio only on moving formats and alt text only on pictures (plan 3.3). */
const EDITING_ONLY_FOR = { audio: ['reel', 'story'], alt_text: ['carousel', 'image'] };
/** The purpose whose posts show their products from the Idea stage on. */
const PRODUCT_PURPOSE = 'product';

/**
 * Where a post is (plan 3.2): 'archived'; 'posted' once the Post step is done, whatever else is open; 'finished' when
 * every step is done or skipped but Post was skipped; otherwise the first step, in order, still to do.
 */
export function currentStage(post) {
    if (post.archived) return 'archived';
    if (stepState(post, 'post') === 'done') return 'posted';
    return STAGE_ORDER.find((step) => stepState(post, step) === 'todo') ?? 'finished';
}

/** Posted while Verification is still To do (a skipped Verification is a choice, not a miss). */
export function postedUnchecked(post) {
    return currentStage(post) === 'posted' && stepState(post, 'verification') === 'todo';
}

/** The six dots of the stage line: each step 'done', 'skipped', 'current' or 'later'. Given `today` (India's date,
 * YYYY-MM-DD), the current step is 'late' once its due day has passed (docs/plans/instagram-look.md, 2.1); without it
 * there is no late mark, as on the post panel. A post with no steps has no dots. */
export function stageDots(post, today = '') {
    if (!post.steps?.length) return [];
    const now = currentStage(post);
    return STAGE_ORDER.map((step) => {
        const state = stepState(post, step);
        if (step === now) return { step, mark: isLate(post, step, today) ? 'late' : 'current' };
        return { step, mark: state === 'done' || state === 'skipped' ? state : 'later' };
    });
}

/** What the panel asks for and shows read only at `stage`: { ask: [fields], read: [fields] }. `unsaved` names the
 * fields typed into since the panel opened: they stay asked for, so words not yet saved never leave the screen (a step
 * marked done meanwhile moves the post on). */
export function peekFields(stage, post, unsaved = []) {
    const kept = unsaved.map((key) => (key === 'ai_label_on' ? 'ai_media' : key)).filter((field) => sectionOf(field));
    const asked = [...(PEEK_ASKS[stage] ?? []), ...peekExtras(stage, post)]
        .filter((field) => fieldShown(field, post) && fitsEditing(stage, field, post));
    const ask = [...asked, ...kept.filter((field) => !asked.includes(field))];
    const read = (PEEK_READS[stage] ?? []).filter((field) => !ask.includes(field) && hasWords(post[field]) && fieldShown(field, post));
    return { ask, read };
}

/** The fields of one section of the full post, as the post's format draws them. */
export function sectionFields(stage, post) {
    return (SECTION_FIELDS[stage] ?? []).filter((field) => fieldShown(field, post));
}

/** The full post's section where a field is written ("Edit on full post" lands there); undefined for no field. */
export function sectionOf(field) {
    return STAGE_ORDER.find((stage) => SECTION_FIELDS[stage].includes(field));
}

/** False when the post's format leaves the field out and it holds no words; the filming place is shown only while the
 * server sends one with the post (INSTAGRAM_CONTENT_ENGINE on). */
export function fieldShown(field, post) {
    if (field === 'place') return 'place' in post;
    return hasWords(post[field]) || !(FORMAT_LEAVES_OUT[post.format] ?? []).includes(field);
}

export function hasWords(value) {
    if (Array.isArray(value)) return value.length > 0;
    if (typeof value === 'string') return value.trim() !== '';
    return Boolean(value);
}

function stepState(post, step) {
    return (post.steps ?? []).find((s) => s.step === step)?.state;
}

/** A step still to do whose due day is before `today` (both YYYY-MM-DD, so they compare as text). */
function isLate(post, step, today) {
    const due = (post.steps ?? []).find((s) => s.step === step)?.due_on;
    return Boolean(today && due && due < today);
}

// The few fields a stage asks for only in some posts: products on a product post's idea; a Story whose Script is
// skipped writes its hook, on-screen text and frames at Editing (the words the brand-rule checks read); a link once posted.
function peekExtras(stage, post) {
    if (stage === 'idea') return post.purpose === PRODUCT_PURPOSE || hasWords(post.products) ? ['products'] : [];
    if (stage === 'editing') return post.format === 'story' && stepState(post, 'script') === 'skipped' ? ['hook', 'on_screen_text', 'story_frames'] : [];
    if (stage === 'posted' || stage === 'finished') return hasWords(post.instagram_url) ? [] : ['instagram_url'];
    return [];
}

function fitsEditing(stage, field, post) {
    const only = EDITING_ONLY_FOR[field];
    if (stage !== 'editing' || !only || hasWords(post[field]) || !(post.format in FORMAT_LEAVES_OUT)) return true;
    return only.includes(post.format);
}

/*
 * The calmer calendar (owner, 18 Dec 2026; docs/plans/instagram-post-panel.md, phase B; behind INSTAGRAM_STAGE_PANEL):
 * a card carries three facts (format, short title, stage with the initials of who has it) and a red mark only when
 * late; colour means the stage, always beside its word. A day shows at most three cards, then "+N more".
 */
export const CARDS_PER_DAY = 3;
/** Two-letter stage codes for the month grid on a phone, where a card is about 28 px wide; a key under the grid names
 * them, so colour is never the only sign of the stage. */
export const STAGE_SHORT = { idea: 'Id', script: 'Sc', shoot: 'Sh', editing: 'Ed', verification: 'Ve', post: 'Po',
    posted: 'Pd', finished: 'Fi', archived: 'Ar' };

/** What one calendar card (or list row) says. `step` is set in "All work" (the card is that step); otherwise the card
 * is the post at its current stage. Returns { stage, word, short (code), ownerId (null for nobody), owner (initials),
 * late }. */
export function cardFacts(post, step, people) {
    if (step) return facts(step.step, STEP_LABEL[step.step], step.owner_id, step.flag === 'late', people);
    const stage = currentStage(post);
    const ownerId = (post.steps ?? []).find((s) => s.step === stage)?.owner_id;
    return facts(stage, STAGE_LABEL[stage], ownerId, Boolean(post.at_risk), people);
}

function facts(stage, word, ownerId, late, people) {
    return { stage, word, short: STAGE_SHORT[stage], ownerId: ownerId ?? null, owner: initials(people, ownerId), late };
}

/** A team member's initials ("Asha Rao" -> "AR", "Asha" -> "AS"); '' for nobody or someone no longer on the team. */
export function initials(people, id) {
    const name = (people ?? []).find((p) => p.id === id)?.name?.trim();
    if (!name) return '';
    const words = name.split(/\s+/);
    return (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.slice(0, 2)).toUpperCase();
}

/** The cards a day shows: all of them once opened, otherwise the first three and how many more there are. */
export function dayCards(items, open = false) {
    if (open || items.length <= CARDS_PER_DAY) return { shown: items, more: 0 };
    return { shown: items.slice(0, CARDS_PER_DAY), more: items.length - CARDS_PER_DAY };
}

