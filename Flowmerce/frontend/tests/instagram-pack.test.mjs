// Run with: node --test tests/instagram-pack.test.mjs   (from the frontend folder; no packages needed)
// A post's final pack (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md, part C). What the server writes,
// checks and stores is pinned in tests/unit/instagram/test_pack*.py; these pin the screen's own rules.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { historyText, peekFields } from '../src/lib/instagram.js';
import { amazonChoices, besidePack, bioLast, bioToChange, captionToPaste, isChecked, keptBesideLinks, packBoxes, packProblems, packSection, packStatus, replyToPaste, showsPack, showsWords, takesLinks } from '../src/lib/instagramPack.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const panel = read('../src/components/instagramPostStage.jsx');
const part = read('../src/components/instagramPack.jsx');

const PACK = { available: true, state: 'ready', final_cut: '', problems: [], words: { reply: 'Here it is:' }, links: null,
    boxes: { caption: 'caption', hashtags: 'hashtags', alt_text: 'alt_text', music: 'audio' } };
const REEL = { format: 'reel', purpose: 'inspirational', products: [] };

test('at Shoot and Editing the two links are pasted, and nothing else is asked for', () => {
    assert.ok(takesLinks(PACK, 'shoot') && takesLinks(PACK, 'editing'));
    assert.ok(!takesLinks(PACK, 'script') && !takesLinks(PACK, 'verification'));
    assert.deepEqual(besidePack(peekFields('editing', REEL, []).ask, PACK, 'editing', []), ['ai_media']);
    assert.ok(besidePack(['assets', 'audio'], PACK, 'editing', ['audio']).includes('audio'), 'a box somebody typed in never leaves the screen');
});

test('editing prompts that are written stand beside the two links; an empty box is not asked for', () => {
    const atEditing = (post) => besidePack(peekFields('editing', post, []).ask, PACK, 'editing', keptBesideLinks(post, []));
    assert.deepEqual(atEditing({ ...REEL, edit_prompts: 'SHOT 1: keep my clip' }), ['edit_prompts', 'ai_media']);
    assert.deepEqual(atEditing({ ...REEL, edit_prompts: '  ' }), ['ai_media']);
    assert.deepEqual(keptBesideLinks(REEL, ['audio']), ['audio'], 'typed boxes stay as before');
    assert.match(panel, /besidePack\([^\n]*keptBesideLinks\(p, unsaved\)\)/, 'the panel uses it');
});

test('at Verification and Post the pack draws its own boxes, typed ones too, once', () => {
    const fields = ['assets', 'caption', 'hashtags', 'alt_text', 'audio', 'cta', 'instagram_url'];
    assert.deepEqual(besidePack(fields, PACK, 'verification', ['caption']), ['assets', 'cta', 'instagram_url']);
    assert.deepEqual(besidePack(fields, { ...PACK, final_cut: 'https://x' }, 'post', []), ['cta', 'instagram_url']);
    assert.deepEqual(packBoxes(PACK, 'verification'), ['caption', 'hashtags', 'alt_text', 'audio']);
    assert.deepEqual(packBoxes(PACK, 'editing'), []);
});

test('while the content engine is off, or its table is missing, the panel is as before', () => {
    for (const pack of [undefined, { available: false, why: 'Run the file' }]) {
        for (const stage of ['shoot', 'editing', 'verification', 'post', 'posted']) {
            assert.deepEqual(besidePack(['assets', 'caption'], pack, stage, []), ['assets', 'caption']);
            assert.ok(!takesLinks(pack, stage) && !showsPack(pack, stage) && !showsWords(pack, stage));
        }
    }
});

test('once posted the links and the reply stay, the words do not', () => {
    assert.ok(showsPack(PACK, 'posted') && !showsWords(PACK, 'posted'));
    assert.ok(!showsPack(PACK, 'idea') && !showsPack(PACK, 'archived'));
    assert.equal(packSection('verification'), 'verification');
    assert.equal(packSection('posted'), 'post');
});

test('the caption is copied with its hashtags under it, as Instagram takes them', () => {
    assert.equal(captionToPaste({ caption: ' One cloth. ', hashtags: '#a #b' }), 'One cloth.\n\n#a #b');
    assert.equal(captionToPaste({ caption: '', hashtags: '#a' }), '#a');
    assert.equal(captionToPaste({ caption: '', hashtags: '' }), '');
});

test('the ready reply carries the link when there is one', () => {
    assert.equal(replyToPaste({ ...PACK, links: { main: { url: 'https://amzn.to/x' } } }), 'Here it is: https://amzn.to/x');
    assert.equal(replyToPaste({ ...PACK, links: { main: null } }), 'Here it is:');
    assert.equal(replyToPaste({ ...PACK, words: null }), '');
});

const BIO = { version: 1, needs: 'https://amzn.to/x', last: { url: 'https://amzn.to/y', by: 'Asha', set_on: '2027-01-12' } };

test('the bio link is asked for at Post, and only while the server says it is another', () => {
    assert.ok(bioToChange({ ...PACK, bio: BIO }, 'post'));
    for (const stage of ['shoot', 'verification', 'posted', 'finished']) assert.ok(!bioToChange({ ...PACK, bio: BIO }, stage), stage);
    assert.ok(!bioToChange({ ...PACK, bio: null }, 'post'));
    assert.ok(!bioToChange(undefined, 'post') && !bioToChange({ available: false }, 'post'), 'nothing while the engine is off');
});

test('it says what the bio link was last set to, when and by whom, or that nobody noted it', () => {
    assert.equal(bioLast(BIO.last), 'The bio link was last set to https://amzn.to/y on 12 Jan by Asha.');
    assert.equal(bioLast(null), 'Nobody has noted yet what the bio link is.');
});

test('Bio changed sends the link and the version the person saw, and only a person who may change things presses it', () => {
    assert.match(part, /pressPack\(page, save, 'bio-changed', \{ version, url: needs \}/);
    assert.match(part, /canChange \? <Button [^>]*onClick=\{noted\}>Bio changed/);
});

test('a link is offered for a private message, never for a caption or a public comment', () => {
    assert.match(part, /in a private message\. A link in a caption or a public comment cannot be tapped\./);
    assert.match(part, /Ready reply for a private message/);
    assert.match(part, /CopyButton text=\{pack\.public_reply\}/, 'the public line is copied without the link');
});

test('the status says what is left to look at', () => {
    assert.equal(packStatus({ ...PACK, state: 'writing' }).word, 'Being written');
    const wrong = [{ part: 'caption', text: 'x' }, { part: 'reply', text: 'y' }];
    assert.equal(packStatus({ ...PACK, problems: wrong }).word, '2 things to check');
    assert.equal(packStatus({ ...PACK, problems: wrong.slice(0, 1) }).word, '1 thing to check');
    assert.equal(packStatus(PACK).word, 'Written');
    assert.equal(packStatus({ ...PACK, words: null }).word, 'Not written yet');
    assert.deepEqual(packProblems({ problems: wrong }, 'reply'), [wrong[1]]);
});

test('an Amazon address is pasted for the store or for one of the post’s products', () => {
    const links = { store_page: null, products: [{ id: 'vine', title: 'Vine Cloth', url: 'https://www.amazon.com/dp/1', pasted: null, why: '' },
        { id: 'rose', title: 'Rose', url: 'https://t', pasted: 'https://t', why: '' }, { id: 'fern', title: 'Fern', url: null, pasted: 'https://f', why: 'None to sell.' }] };
    const choices = amazonChoices(links);
    assert.deepEqual(choices.map((c) => [c.key, c.url]), [['', ''], ['vine', ''], ['rose', 'https://t'], ['fern', 'https://f']], 'a link Flowmerce built is not shown as pasted');
    assert.equal(choices[3].why, 'None to sell.', 'a kept link that is not in use says why, and can be taken away');
});

test('a post is checked once approved or posted, not when the check is skipped', () => {
    const post = (verification, sent) => ({ steps: [{ step: 'editing', state: 'done' }, { step: 'verification', state: verification }, { step: 'post', state: sent }] });
    assert.ok(isChecked(post('done', 'todo')) && isChecked(post('todo', 'done')));
    assert.ok(!isChecked(post('skipped', 'todo')) && !isChecked(post('todo', 'todo')));
});

test('the history names the pack and the links', () => {
    assert.equal(historyText({ change: { pack: 'written' } }, []), 'Final pack written');
    assert.equal(historyText({ change: { link: 'Final cut' } }, []), 'Final cut: link saved');
});

test('what costs money or closes steps says so before the press', () => {
    assert.match(part, /Saving it closes Shoot and Editing\./);
    assert.match(part, /write_usd\.toFixed\(2\)/);
    assert.match(part, /twice that if the first try fails a check/);
    assert.match(panel, /approves \? 'Approve'/);
    assert.match(panel, /disabled=\{!!save\.busy \|\| unread\}/, 'words still being written cannot be approved');
});

test('every link opens apart and only https addresses are links', () => {
    for (const [tag] of part.matchAll(/<a [^>]+>/g)) assert.match(tag, /rel="noopener noreferrer"/);
    assert.match(part, /\^https:\\\/\\\//);
    assert.doesNotMatch(part, /dangerouslySetInnerHTML/);
});
