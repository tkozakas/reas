% A part of a curve C that has an inner point of C as an end point
% cannot contain both of two distinct end points of C.
% Uses end_point_inherited.
include('Axioms/GEO004+0.ax').
fof(end_point_inherited,axiom, ! [A,B,P] : ( ( part_of(B,A) & end_point(P,A) & incident_c(P,B) ) => end_point(P,B) ) ).
fof(part_misses_an_end,conjecture, ! [C,E1,E2,M,K] : ~ ( end_point(E1,C) & end_point(E2,C) & E1 != E2 & inner_point(M,C) & part_of(K,C) & end_point(M,K) & incident_c(E1,K) & incident_c(E2,K) ) ).
