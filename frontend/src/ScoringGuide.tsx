import i18next from "i18next";

export function ScoringGuide({days}: {days: number}) {
  // Display only. The backend awards points in app/scoring.py and app/game.py.
  const identityPoints = 2 * days;
  const groups = [
    {key: "positivePoints", tone: "positive", rows: [
      ["pointsNote", "+1"], ["pointsAssign", "+1"], ["pointsRating", "+1–5"],
      ["pointsAuto", "+3"], ["pointsCompensationRated", "+1–5"], ["pointsCompensationAuto", "+3"], ["pointsCorrect", "+" + identityPoints],
    ]},
    {key: "pointPenalties", tone: "negative", rows: [
      ["pointsNoAssignment", "−3"], ["pointsMissedRating", "−2"], ["pointsTriple", "−5"],
      ["pointsReversal", "−1"], ["pointsDiscovered", "−" + identityPoints],
    ]},
    {key: "neutralPoints", tone: "neutral", rows: [
      ["pointsCompensationAssignment", "0"], ["pointsSafety", "0"], ["pointsUnfinished", "0"], ["pointsNoGuess", "0"], ["pointsExtras", "0"],
    ]},
  ];
  return <details className="panel">
    <summary>{i18next.t("scoringGuide")}</summary>
    <div className="scoring-groups">
      {groups.map(({key, tone, rows}) => <section className={`score-guide score-guide-${tone}`} key={key}>
        <h3>{i18next.t(key)}</h3>
        <dl>{rows.map(([label, points]) => <div key={label}>
          <dt>{i18next.t(label)}</dt><dd>{points}</dd>
        </div>)}</dl>
      </section>)}
    </div>
  </details>;
}
