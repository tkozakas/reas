% A curve with two distinct end points E1, E2 has two meeting parts D1, D2
% with E1 on D1 and not on D2.
% Uses meet_symmetric, split_halves_exclusive and sum_parts.
include('Axioms/GEO004+0.ax').
fof(meet_symmetric,axiom, ! [P,C,C1] : ( meet(P,C,C1) => meet(P,C1,C) ) ).
fof(split_halves_exclusive,axiom, ! [C,M,K1,K2,E1,E2] : ( ( end_point(E1,C) & end_point(E2,C) & E1 != E2 & inner_point(M,C) & meet(M,K1,K2) & C = sum(K1,K2) ) => ( ( incident_c(E1,K1) & ~ incident_c(E1,K2) ) | ( incident_c(E1,K2) & ~ incident_c(E1,K1) ) ) ) ).
fof(sum_parts,axiom, ! [C,K1,K2] : ( C = sum(K1,K2) => ( part_of(K1,C) & part_of(K2,C) ) ) ).
fof(split_separating_end,conjecture, ! [C,E1,E2] : ( ( end_point(E1,C) & end_point(E2,C) & E1 != E2 ) => ? [M,D1,D2] : ( part_of(D1,C) & part_of(D2,C) & meet(M,D1,D2) & incident_c(E1,D1) & ~ incident_c(E1,D2) ) ) ).
