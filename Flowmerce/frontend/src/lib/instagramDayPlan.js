/*
 * Instagram: the day plan's words (owner, 29 Dec 2026; docs/plans/instagram-day-plan.md; behind INSTAGRAM_DAY_PLAN).
 * Pure helpers for components/instagramDayPlan.jsx: nothing here fetches or saves. The rules themselves are the server's
 * (backend modules/instagram/picture_prompts.py and best_time.py).
 */
import { fmtInt } from './format.js';

const HOURS_A_DAY = 24;

/** Picture prompts are for a carousel, while the day plan is on (the page's own answer says so). */
export const hasPicturePrompts = (page) => !!page.day_plan && page.post.format === 'carousel';

/** A time can be suggested once the post has a date, while the day plan is on. */
export const canSuggestTime = (page, day) => !!page.day_plan && /^\d{4}-\d{2}-\d{2}$/.test(day ?? '');

/** Where a time is asked for: the post's brand and its date in the store's own zone. */
export function bestTimePath(brand, day) {
    return `/instagram/best-time?brand=${encodeURIComponent(brand)}&day=${encodeURIComponent(day)}`;
}

/** 8 -> "08:00"; the end of the day is "24:00", as the store's clock reads it. */
export const hourText = (hour) => `${String(Math.min(hour, HOURS_A_DAY)).padStart(2, '0')}:00`;

/** "America/New_York" -> "New York", as the post's own time line says it. */
export const zonePlace = (zone) => String(zone ?? '').split('/').pop().replace(/_/g, ' ');

/** The suggestion in one line, or why there is none. */
export function bestTimeLine(found) {
    if (!found.available) return found.why;
    const hours = `${hourText(found.from_hour)} to ${hourText(found.to_hour)} ${zonePlace(found.timezone)} time`;
    return `${found.weekday}s, ${hours}: ${fmtInt(found.in_window)} of that weekday's ${fmtInt(found.that_day)} ${found.counted} in the last ${found.days} days.`;
}

/** The post's products the shop has no photo of, which no prompt may show. */
export function leftOutText(titles) {
    return `Left out of every prompt, as the shop's product list has no photo of ${titles.length === 1 ? 'it' : 'them'}: ${titles.join(', ')}.`;
}

/** The name of a slide's prompt when copied: "Slide 2 prompt copied. Attach 1 product photo." */
export function copiedText(slide) {
    const n = slide.products.length;
    return `Slide ${slide.n} prompt copied. Attach ${n === 1 ? 'its product photo' : `its ${n} product photos`} in Higgsfield or Gemini.`;
}
