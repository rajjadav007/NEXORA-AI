import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  getLearningAssistantContext,
  listConversations,
  createConversation,
  getConversation,
  updateConversation,
  clearConversation,
  deleteConversation,
  sendLearningMessage,
  toggleMessageBookmark,
  listSavedLearningItems,
} from '../src/services/learningAssistantService.js';

describe('learningAssistantService - Feature 43 AI Learning Assistant', () => {
  it('validates modes, difficulty, message body, and required identifiers before calling fetch', async () => {
    await assert.rejects(() => getLearningAssistantContext({ mode: 'invalid' }), /invalid learning mode/i);
    await assert.rejects(() => createConversation({ mode: 'bad' }), /invalid learning mode/i);
    await assert.rejects(() => createConversation({ difficulty: 'expert' }), /invalid difficulty/i);
    await assert.rejects(() => getConversation(''), /required/i);
    await assert.rejects(() => updateConversation('', { title: 'x' }), /required/i);
    await assert.rejects(() => clearConversation(''), /required/i);
    await assert.rejects(() => deleteConversation(''), /required/i);
    await assert.rejects(() => sendLearningMessage({ message: '   ' }), /empty/i);
    await assert.rejects(() => sendLearningMessage({ message: 'hi', action: 'hack' }), /invalid chat action/i);
    await assert.rejects(() => toggleMessageBookmark('', { isBookmarked: true }), /required/i);
    await assert.rejects(() => toggleMessageBookmark('m1', {}), /at least one/i);
  });

  it('constructs expected endpoints, methods, X-User-Id headers, and payloads', async () => {
    const originalFetch = global.fetch;
    const calls = [];
    global.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return { ok: true, json: async () => ({ success: true, data: {} }) };
    };

    try {
      await getLearningAssistantContext({ roadmapId: 'rm1', mode: 'code' }, 'u1');
      await listConversations('u1');
      await createConversation({ title: 'K8s Doubt', mode: 'explain', difficulty: 'beginner', roadmapId: 'rm1' }, 'u1');
      await getConversation('c1', 'u1');
      await updateConversation('c1', { title: 'Updated Title', mode: 'interview' }, 'u1');
      await clearConversation('c1', 'u1');
      await deleteConversation('c1', 'u1');
      await sendLearningMessage({ message: 'Explain closures', mode: 'explain', difficulty: 'intermediate' }, 'u1');
      await sendLearningMessage(
        {
          conversationId: 'c1',
          message: 'Debug this',
          mode: 'code',
          action: 'debug',
          codeSnippet: 'print(1/0)',
          codeLanguage: 'python',
        },
        'u1'
      );
      await toggleMessageBookmark('m1', { isBookmarked: true, isSavedExplanation: true, savedTitle: 'Closures' }, 'u1');
      await listSavedLearningItems('bookmarked', 'u1');

      assert.ok(calls[0].url.includes('/learning-assistant/context?roadmap_id=rm1&mode=code'));
      assert.strictEqual(calls[0].headers['X-User-Id'], 'u1');

      assert.ok(calls[1].url.endsWith('/learning-assistant/conversations'));
      assert.strictEqual(calls[1].method, 'GET');

      assert.ok(calls[2].url.endsWith('/learning-assistant/conversations'));
      assert.strictEqual(calls[2].method, 'POST');
      assert.strictEqual(JSON.parse(calls[2].body).difficulty, 'beginner');

      assert.ok(calls[3].url.endsWith('/learning-assistant/conversations/c1'));
      assert.ok(calls[4].url.endsWith('/learning-assistant/conversations/c1'));
      assert.strictEqual(calls[4].method, 'PATCH');

      assert.ok(calls[5].url.endsWith('/learning-assistant/conversations/c1/clear'));
      assert.strictEqual(calls[5].method, 'POST');

      assert.ok(calls[6].url.endsWith('/learning-assistant/conversations/c1'));
      assert.strictEqual(calls[6].method, 'DELETE');

      assert.ok(calls[7].url.endsWith('/learning-assistant/chat'));
      assert.strictEqual(calls[7].method, 'POST');

      assert.ok(calls[8].url.endsWith('/learning-assistant/conversations/c1/chat'));
      const debugBody = JSON.parse(calls[8].body);
      assert.strictEqual(debugBody.action, 'debug');
      assert.strictEqual(debugBody.code_language, 'python');

      assert.ok(calls[9].url.endsWith('/learning-assistant/messages/m1/bookmark'));
      assert.strictEqual(calls[9].method, 'PATCH');
      assert.strictEqual(JSON.parse(calls[9].body).is_bookmarked, true);

      assert.ok(calls[10].url.includes('/learning-assistant/saved?kind=bookmarked'));
    } finally {
      global.fetch = originalFetch;
    }
  });
});
