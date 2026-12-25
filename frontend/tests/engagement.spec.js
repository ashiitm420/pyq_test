import { it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import Records from '../src/Records.vue';
import QuizRecap from '../src/QuizRecap.vue';
import { offerExamSupport } from '../src/examSupport';
import { api } from '../src/api';

vi.mock('../src/api', () => ({ api: vi.fn(), go: vi.fn(), session: {} }));

const attempt = {
  id: 5, status: 'SUBMITTED', mode: 'exam', title: 'Quiz 1',
  expires_at: 2000000000, palette: [], result: { score: 5, total_marks: 10, percentage: 50 },
};
const mountResult = (id = attempt.id) => mount(Records, {
  props: { route: '/result/' + id },
  global: { stubs: { ShareResult: true } },
});

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  offerExamSupport(null);
  vi.resetAllMocks();
  api.mockResolvedValue(attempt);
});

it('offers support once immediately after each exam submission and keeps review available', async () => {
  offerExamSupport(attempt);
  const first = mountResult();
  await flushPromises();
  expect(first.get('.exam-support').text()).toContain('Help keep MauryaHub running');
  expect(first.get('.result-question-summary').text()).toContain('Question review');
  expect(first.get('dialog.exam-support').element.open).toBe(true);
  expect(first.find('.support-dialog').exists()).toBe(false);
  expect(api.mock.calls).toEqual([['/attempts/5']]);
  await first.get('.exam-support .btn-light').trigger('click');
  expect(first.find('.exam-support').exists()).toBe(false);
  first.unmount();

  const revisit = mountResult();
  await flushPromises();
  expect(revisit.find('.exam-support').exists()).toBe(false);
  revisit.unmount();

  const next = { ...attempt, id: 6 };
  offerExamSupport(next);
  api.mockResolvedValue(next);
  const second = mountResult(6);
  await flushPromises();
  expect(second.get('dialog.exam-support').element.open).toBe(true);
  await second.get('.exam-support .btn-primary').trigger('click');
  expect(second.find('dialog.exam-support').exists()).toBe(false);
  await vi.waitFor(() => expect(second.get('[role="dialog"]').text()).toContain('Continue to payment'));
  expect(api.mock.calls).toEqual([['/attempts/5'], ['/attempts/5'], ['/attempts/6']]);
  second.unmount();
});

it('dismisses the support popup on Escape', async () => {
  offerExamSupport(attempt);
  const result = mountResult();
  await flushPromises();
  await result.get('dialog.exam-support').trigger('cancel');
  expect(result.find('dialog.exam-support').exists()).toBe(false);
  result.unmount();
});

it('skips the support popup on practice results and direct result visits', async () => {
  const practice = { ...attempt, mode: 'practice' };
  offerExamSupport(practice);
  api.mockResolvedValue(practice);
  const result = mountResult();
  await flushPromises();
  expect(result.find('.exam-support').exists()).toBe(false);
  result.unmount();

  api.mockResolvedValue(attempt);
  const directVisit = mountResult();
  await flushPromises();
  expect(directVisit.find('.exam-support').exists()).toBe(false);
  directVisit.unmount();
});

it('renders real snapshot numbers and no live request', () => {
  const w = mount(QuizRecap);
  for (const n of ['1,000','5,900','1,400','600','1,100','22,800','50','26,400']) expect(w.text()).toContain(n);
  for (const label of ['Hours practised','Questions attempted','Courses covered','Questions in the bank','Most practised courses']) expect(w.text()).toContain(label);
  expect(w.findAll('.recap-courses li')).toHaveLength(5);
  expect(w.find('.recap-courses li').text()).toContain('AI: Search Methods for Problem Solving');
  expect(w.find('.recap-courses li').text()).toContain('800+ sessions');
  expect(w.text()).toContain('24 Dec 2026');
  expect(w.text()).toContain('Reach estimated from participating browsers');
  expect(w.text()).not.toContain('QUIZ 1');
  expect(api).not.toHaveBeenCalled();
  w.unmount();
});
