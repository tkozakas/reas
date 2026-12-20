% Some curve has two disjoint parts U1, B2 whose sum is not the curve itself.
% Uses end_point_inherited and nested_split.
include('Axioms/GEO004+0.ax').
fof(end_point_inherited,axiom, ! [A,B,P] : ( ( part_of(B,A) & end_point(P,A) & incident_c(P,B) ) => end_point(P,B) ) ).
fof(nested_split,axiom, ? [A,B1,B2,Q,U1,U2,Q1] : ( part_of(B1,A) & part_of(B2,A) & ! [Z] : ( ( incident_c(Z,B1) & incident_c(Z,B2) ) => Z = Q ) & end_point(Q,B1) & part_of(U1,B1) & part_of(U2,B1) & meet(Q1,U2,U1) & incident_c(Q,U2) & ~ incident_c(Q,U1) ) ).
fof(disjoint_proper_parts,conjecture, ? [A,U1,B2] : ( part_of(U1,A) & part_of(B2,A) & ! [Z] : ~ ( incident_c(Z,U1) & incident_c(Z,B2) ) & sum(U1,B2) != A ) ).
