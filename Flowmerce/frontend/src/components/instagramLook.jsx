'use client';
/*
 * The Flowmerce look for Instagram (owner, 21 Dec 2026; docs/plans/instagram-look.md), shown while INSTAGRAM_NEW_LOOK
 * is on. The small pieces every Instagram page shares:
 *
 *   useNewLook   whether the switch is on (the server lists it in pagesOff while it is off).
 *   FormatIcon   the format's icon in a soft square, with the format's name for screen readers.
 *   StepDots     six small dots, Idea → Post: done, skipped, now, late (now and past its due day), to come.
 *   TodayPlan    Today's plan card, in the Ads plan-card style: a stripe, the date, three figures and one line.
 *
 * Visual only: nothing here reads or saves. Colours come from the theme (--theme-*, --ok, --info, --crit), never from
 * Instagram's own colours or logo. A post whose steps did not come back shows no dots; an unknown format, the picture.
 */
import { useApp } from '../lib/app';
import { fmtDate } from '../lib/format';
import { FORMAT_ICON, STEP_LABEL, labelOf, stageDots } from '../lib/instagram';
import { planLine, planState } from '../lib/instagramLook';
import { Icon } from './Icon';

const MARK_WORD = { done: 'done', skipped: 'skipped', current: 'now', late: 'late', later: 'to come' };
const FIGURE_TONE = { late: 'low', dueToday: 'usual', postsThisWeek: '' };

/** True while INSTAGRAM_NEW_LOOK is on. */
export function useNewLook() {
    const { me } = useApp();
    return !(me?.pagesOff ?? []).includes('instagramNewLook');
}

export function FormatIcon({ format, lists }) {
    const name = labelOf(lists, 'format', format);
    return (<span className="ig-format" title={name}>
      <Icon name={FORMAT_ICON[format] ?? 'image'} size="sm" title={name}/>
    </span>);
}

/** `post` needs its steps (step, state, due_on); `today` is India's date, so a late current step shows late. */
export function StepDots({ post, today }) {
    const dots = stageDots(post, today);
    if (!dots.length) return null;
    const says = dots.map(({ step, mark }) => `${STEP_LABEL[step]} ${MARK_WORD[mark]}`).join(', ');
    // Spans, not a list: the dots also sit inside calendar cards, which are buttons.
    return (<span className="ig-dots" role="img" aria-label={`Steps: ${says}`} title={says}>
      {dots.map(({ step, mark }) => <span key={step} className={mark}/>)}
    </span>);
}

/** `figures` from todayFigures(); `controls` sit at the right of the head; `foot` under the figures. */
export function TodayPlan({ figures, today, controls, foot }) {
    return (<section className={`card ads-plan s-${planState(figures)} span-12 ig-plan`} aria-labelledby="ig-plan-title">
      <div className="ads-plan-head">
        <h2 id="ig-plan-title" className="ig-plan-title">Today&rsquo;s plan</h2>
        <span className="muted small">{fmtDate(today, { weekday: 'long', day: 'numeric', month: 'long' })}</span>
        <span className="ig-plan-controls">{controls}</span>
      </div>
      <div className="ig-plan-body">
        <div className="ig-plan-figs">
          <Figure label="Late" value={figures.late} tone={figures.late ? FIGURE_TONE.late : 'good'}/>
          <Figure label="Due today" value={figures.dueToday} tone={figures.dueToday ? FIGURE_TONE.dueToday : ''}/>
          <Figure label="Posts this week" value={figures.postsThisWeek} tone={FIGURE_TONE.postsThisWeek}/>
        </div>
        <p className="ig-plan-line">{planLine(figures)}</p>
      </div>
      {foot}
    </section>);
}

/** A figure; its tone is a small theme-coloured dot by the label (the number stays dark, so it reads on any screen). */
function Figure({ label, value, tone }) {
    return (<div className="ig-fig">
      <span className="kpi-label">{tone ? <i className={`ig-fig-dot ig-tone-${tone}`} aria-hidden="true"/> : null}{label}</span>
      <span className="kpi-value">{value}</span>
    </div>);
}
