import { BookOpenCheck, GraduationCap } from 'lucide-react';

export function LearningConstellation() {
  return (
    <div className="learning-constellation" aria-hidden="true">
      <span className="constellation-dot constellation-dot--one" />
      <span className="constellation-dot constellation-dot--two" />
      <span className="constellation-dot constellation-dot--three" />
      <span className="constellation-dot constellation-dot--four" />
      <div className="constellation-book">
        <BookOpenCheck className="h-10 w-10" strokeWidth={1.35} />
      </div>
      <div className="constellation-cap">
        <GraduationCap className="h-6 w-6" strokeWidth={1.7} />
      </div>
    </div>
  );
}
