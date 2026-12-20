# A contradiction that the model found

Gemini 4 Carbon was asked to prove TPTP problems that nobody has solved. For 19 of them it wrote a Lean proof that the checker accepted. Each proof shows that the axioms these problems share (`Axioms/GEO004+0.ax` in TPTP) contradict each other, so any conclusion follows from them.

- [`carbon-proof.txt`](carbon-proof.txt) - the proof as the model wrote it for the problem `GEO128+1`. The provider hides the model's reasoning, so this proof is the source.
- [`inconsistent.lean`](inconsistent.lean) - the same proof as a Lean theorem that derives a contradiction from the axioms alone. Lean accepts it.
- [`steps/`](steps) - the main steps of the proof as separate problems. Vampire confirms every step on the original TPTP file, and E confirms 11 of the 17.

Check it yourself with `scripts/check-geo004.sh` from the repository root. It needs `lean` and `vampire`.

## Why the axioms contradict

The axioms come from Eschenbach, Habel and Kulik, [Representing Simple Trajectories as Oriented Curves](https://cdn.aaai.org/FLAIRS/1999/FLAIRS99-077.pdf) (1999). There the sum of two curves is a partial operation: two curves without a common point have no sum. TPTP writes the sum as a function, `sum(C1,C2)`, so every two curves have a sum. The proof uses the sum of two curves without a common point, in two places. The error is in the TPTP version of the axioms, not in the paper.

So the 19 proofs do not prove the geometry theorems of the paper. They show that in TPTP these problems follow from their axioms for a trivial reason.

TPTP lists these axioms as consistent, and its maintainers have not confirmed the finding yet.
