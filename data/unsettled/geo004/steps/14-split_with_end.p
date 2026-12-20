% Some curve has two meeting parts B1, B2 where B1 has an end point P0 not on B2,
% distinct from the meeting point Q, which is also an end point of B1.
% Uses end_point_inherited, split_separating_end and curve_with_two_ends.
include('Axioms/GEO004+0.ax').
fof(end_point_inherited,axiom, ! [A,B,P] : ( ( part_of(B,A) & end_point(P,A) & incident_c(P,B) ) => end_point(P,B) ) ).
fof(split_separating_end,axiom, ! [C,E1,E2] : ( ( end_point(E1,C) & end_point(E2,C) & E1 != E2 ) => ? [M,D1,D2] : ( part_of(D1,C) & part_of(D2,C) & meet(M,D1,D2) & incident_c(E1,D1) & ~ incident_c(E1,D2) ) ) ).
fof(curve_with_two_ends,axiom, ? [A,P0,R] : ( end_point(P0,A) & end_point(R,A) & P0 != R ) ).
fof(split_with_end,conjecture, ? [A,B1,B2,Q,P0] : ( part_of(B1,A) & part_of(B2,A) & meet(Q,B1,B2) & end_point(P0,B1) & ~ incident_c(P0,B2) & end_point(Q,B1) & Q != P0 ) ).
