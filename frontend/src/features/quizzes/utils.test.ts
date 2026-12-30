import { describe, expect, it } from 'vitest';
import {
  countQuestionsByConfiguredTypes,
  filterApprovedReferences,
  formatRemainingTime,
  getCurrentQuestionVersions,
  getQuestionStatus,
  isMarkingConfigurationComplete,
} from './utils';
import { QUESTION_TYPE_OPTIONS, type AdminQuestion, type QuestionType } from './types';

describe('assessment question helpers', () => {
  it('formats server-provided remaining time without allowing negative values', () => {
    expect(formatRemainingTime(3_661_900)).toBe('01:01:01');
    expect(formatRemainingTime(59_999)).toBe('00:00:59');
    expect(formatRemainingTime(-1)).toBe('00:00:00');
  });

  it('distinguishes unanswered, answered, marked, and answered-marked states', () => {
    expect(getQuestionStatus({ selected_option_id: null, is_marked_for_review: false })).toBe(
      'unanswered',
    );
    expect(getQuestionStatus({ selected_option_id: 'B', is_marked_for_review: false })).toBe(
      'answered',
    );
    expect(getQuestionStatus({ selected_option_id: null, is_marked_for_review: true })).toBe(
      'review',
    );
    expect(getQuestionStatus({ selected_option_id: 'D', is_marked_for_review: true })).toBe(
      'answered-review',
    );
  });

  it('uses the latest version for publish eligibility, even when it is unverified', () => {
    const versions = [
      { id: 'stable-1', version_number: 1, verification_status: 'verified' },
      { id: 'stable-1', version_number: 2, verification_status: 'draft' },
      { id: 'stable-2', version_number: 1, verification_status: 'verified' },
    ] as AdminQuestion[];

    expect(
      getCurrentQuestionVersions(versions).map((question) => [
        question.id,
        question.verification_status,
      ]),
    ).toEqual([
      ['stable-1', 'draft'],
      ['stable-2', 'verified'],
    ]);
  });

  it('lists every backend-supported format and counts candidates matching any configured type', () => {
    const supportedTypes: QuestionType[] = [
      'single_choice',
      'match_the_following',
      'statement_based',
      'assertion_reason',
      'chronology',
      'data_calculation',
    ];
    expect(QUESTION_TYPE_OPTIONS.map((option) => option.value)).toEqual(supportedTypes);

    const candidates = [
      { question_type: 'single_choice' },
      { question_type: 'chronology' },
      { question_type: 'assertion_reason' },
      { question_type: 'data_calculation' },
    ] as Pick<AdminQuestion, 'question_type'>[];
    expect(countQuestionsByConfiguredTypes(['chronology', 'assertion_reason'], candidates)).toBe(2);
  });

  it('only exposes approved source references and requires an explicit marking rule', () => {
    const references = [
      {
        id: 'approved',
        title: 'Approved source',
        is_approved: true,
        source_type: 'book',
        authors: null,
        url: null,
        pages: {},
        language_code: 'en',
      },
      {
        id: 'pending',
        title: 'Pending source',
        is_approved: false,
        source_type: 'book',
        authors: null,
        url: null,
        pages: {},
        language_code: 'en',
      },
    ] as const;
    expect(filterApprovedReferences(references).map((reference) => reference.id)).toEqual([
      'approved',
    ]);

    expect(isMarkingConfigurationComplete('', 'no_penalty', '', '')).toBe(false);
    expect(isMarkingConfigurationComplete('1', 'unset', '', '')).toBe(false);
    expect(isMarkingConfigurationComplete('1', 'no_penalty', '', '')).toBe(true);
    expect(isMarkingConfigurationComplete('1.5', 'penalty', '1', '4')).toBe(true);
    expect(isMarkingConfigurationComplete('1', 'penalty', '5', '4')).toBe(false);
    expect(isMarkingConfigurationComplete('1', 'penalty', '', '')).toBe(false);
  });
});
