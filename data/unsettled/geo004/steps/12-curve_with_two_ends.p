% Some curve has two distinct end points.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(curve_with_two_ends,conjecture, ? [A,P0,R] : ( end_point(P0,A) & end_point(R,A) & P0 != R ) ).
