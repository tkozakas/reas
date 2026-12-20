% When a curve with two distinct end points is the sum of two curves meeting at an inner
% point, each end point lies on exactly one of the two.
% Uses part_misses_an_end and sum_parts.
include('Axioms/GEO004+0.ax').
fof(part_misses_an_end,axiom, ! [C,E1,E2,M,K] : ~ ( end_point(E1,C) & end_point(E2,C) & E1 != E2 & inner_point(M,C) & part_of(K,C) & end_point(M,K) & incident_c(E1,K) & incident_c(E2,K) ) ).
fof(sum_parts,axiom, ! [C,K1,K2] : ( C = sum(K1,K2) => ( part_of(K1,C) & part_of(K2,C) ) ) ).
fof(split_halves_exclusive,conjecture, ! [C,M,K1,K2,E1,E2] : ( ( end_point(E1,C) & end_point(E2,C) & E1 != E2 & inner_point(M,C) & meet(M,K1,K2) & C = sum(K1,K2) ) => ( ( incident_c(E1,K1) & ~ incident_c(E1,K2) ) | ( incident_c(E1,K2) & ~ incident_c(E1,K1) ) ) ) ).
