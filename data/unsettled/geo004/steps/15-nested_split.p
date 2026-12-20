% Some curve has parts B1, B2 sharing only the point Q, an end point of B1, and B1 has two
% meeting parts U2, U1 with Q on U2 and not on U1.
% Uses end_point_inherited, split_separating_end, meet_single_common_point and split_with_end.
include('Axioms/GEO004+0.ax').
fof(end_point_inherited,axiom, ! [A,B,P] : ( ( part_of(B,A) & end_point(P,A) & incident_c(P,B) ) => end_point(P,B) ) ).
fof(split_separating_end,axiom, ! [C,E1,E2] : ( ( end_point(E1,C) & end_point(E2,C) & E1 != E2 ) => ? [M,D1,D2] : ( part_of(D1,C) & part_of(D2,C) & meet(M,D1,D2) & incident_c(E1,D1) & ~ incident_c(E1,D2) ) ) ).
fof(meet_single_common_point,axiom, ! [B1,B2,Q,P0,Z] : ( ( meet(Q,B1,B2) & end_point(P0,B1) & ~ incident_c(P0,B2) & incident_c(Z,B1) & incident_c(Z,B2) ) => Z = Q ) ).
fof(split_with_end,axiom, ? [A,B1,B2,Q,P0] : ( part_of(B1,A) & part_of(B2,A) & meet(Q,B1,B2) & end_point(P0,B1) & ~ incident_c(P0,B2) & end_point(Q,B1) & Q != P0 ) ).
fof(nested_split,conjecture, ? [A,B1,B2,Q,U1,U2,Q1] : ( part_of(B1,A) & part_of(B2,A) & ! [Z] : ( ( incident_c(Z,B1) & incident_c(Z,B2) ) => Z = Q ) & end_point(Q,B1) & part_of(U1,B1) & part_of(U2,B1) & meet(Q1,U2,U1) & incident_c(Q,U2) & ~ incident_c(Q,U1) ) ).
