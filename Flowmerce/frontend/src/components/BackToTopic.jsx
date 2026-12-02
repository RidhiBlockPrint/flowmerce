'use client';
import { useState } from 'react';
import { api } from '../lib/api';
import { ConfirmDialog, useToast } from './overlays';

/** "Write myself" or "Draft with Claude" pressed by mistake: a draft from a topic that was never approved, scheduled
 *  or sent to Shopify can go back to Topics (POST /articles/:id/back-to-topic). */
export const canGoBack = (a) => !!a.topic_id && ['idea', 'draft', 'changes_requested'].includes(a.status) && !a.approved_hash && !a.shopify_article_id && !a.shopify_published;

export function BackToTopicDialog({ article, onClose, onDone }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const go = async () => {
        setBusy(true);
        try {
            await api.post(`/articles/${article.id}/back-to-topic`);
            toast.ok(`“${article.title}” is back under Topics.`);
            onDone();
        }
        catch (e) {
            toast.error(e);
            setBusy(false);
        }
    };
    const blank = article.status === 'idea';
    return (<ConfirmDialog title="Move back to Topics?" confirmLabel="Back to topics" danger={!blank} busy={busy} onClose={onClose} onConfirm={go}>
      <p style={{ margin: 0 }}>“{article.title}” goes back under <b>Topics</b> as an approved topic, as before you started it. You can then press <b>Write myself</b> or <b>Draft with Claude</b> again.</p>
      <p className="small mt-8" style={{ marginBottom: 0 }}>{blank ? 'It has no text yet, so nothing is lost.' : <>The draft{article.version > 1 ? ` (version ${article.version})` : ''} and any text in it are deleted. If you want to keep the text, open it and copy it first.</>}</p>
    </ConfirmDialog>);
}
