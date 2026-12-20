% The sum of two disjoint curves has no end point.
% Uses disjoint_union_no_end.
include('Axioms/GEO004+0.ax').
fof(disjoint_union_no_end,axiom, ! [S,X,V1,V2] : ~ ( ! [Z] : ( incident_c(Z,S) <=> ( incident_c(Z,V1) | incident_c(Z,V2) ) ) & ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) & end_point(X,S) & incident_c(X,V1) ) ).
fof(disjoint_sum_closed,conjecture, ! [V1,V2] : ( ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) => ~ ? [X] : end_point(X,sum(V1,V2)) ) ).
