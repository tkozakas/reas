% Every curve is the sum of two curves that meet.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(curve_splits,conjecture, ! [V1] : ? [M,D1,D2] : ( meet(M,D1,D2) & V1 = sum(D1,D2) ) ).
