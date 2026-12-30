import type { ClassroomQuizQuestion, ClassroomQuizResult } from '../types';
import { formatQuizScore } from '../utils';

export function ClassroomQuizQuestionView({
  question,
  index,
  answer,
  onAnswer,
}: {
  question: ClassroomQuizQuestion;
  index: number;
  answer: 'A' | 'B' | 'C' | 'D' | undefined;
  onAnswer: (optionId: 'A' | 'B' | 'C' | 'D') => void;
}) {
  return (
    <fieldset className="border border-slate-200 p-4">
      <legend className="px-1 text-sm font-bold text-slate-900">
        {index + 1}. {question.question}
      </legend>
      <div className="mt-3 space-y-2">
        {question.options.map((option) => (
          <label key={option.option_id} className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="radio"
              name={question.id}
              value={option.option_id}
              checked={answer === option.option_id}
              onChange={() => {
                onAnswer(option.option_id);
              }}
            />
            {option.text}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function ClassroomQuizResultView({ result }: { result: ClassroomQuizResult }) {
  return (
    <div className="space-y-3" role="status">
      <p className="text-sm font-bold text-emerald-800">Score: {formatQuizScore(result)}</p>
      {result.results.map((item) => (
        <p key={item.id} className="text-xs leading-5 text-slate-600">
          <strong>
            {item.is_correct ? 'Correct' : `Correct answer: ${item.correct_option_id}`}.
          </strong>{' '}
          {item.explanation}
        </p>
      ))}
    </div>
  );
}
