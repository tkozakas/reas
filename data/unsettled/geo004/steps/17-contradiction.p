% No conjecture: the axioms with disjoint_sum_closed and disjoint_proper_parts are unsatisfiable,
% since the sum of the two disjoint parts is a proper part of a curve, hence open, yet has no end point.
% Uses disjoint_sum_closed and disjoint_proper_parts.
include('Axioms/GEO004+0.ax').
fof(disjoint_sum_closed,axiom, ! [V1,V2] : ( ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) => ~ ? [X] : end_point(X,sum(V1,V2)) ) ).
fof(disjoint_proper_parts,axiom, ? [A,U1,B2] : ( part_of(U1,A) & part_of(B2,A) & ! [Z] : ~ ( incident_c(Z,U1) & incident_c(Z,B2) ) & sum(U1,B2) != A ) ).
