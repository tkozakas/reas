% If S consists of the points of two disjoint curves V1, V2 and V1 is the sum of two meeting
% curves, no end point of S lies on V1.
% Uses disjoint_union_no_end_half and sum_parts.
include('Axioms/GEO004+0.ax').
fof(disjoint_union_no_end_half,axiom, ! [S,X,V1,V2,W1,W2] : ~ ( ! [Z] : ( incident_c(Z,S) <=> ( incident_c(Z,V1) | incident_c(Z,V2) ) ) & ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) & end_point(X,S) & incident_c(X,V1) & part_of(W1,V1) & part_of(W2,V1) & ! [Z] : ( ( incident_c(Z,W1) & incident_c(Z,W2) ) => end_point(Z,W2) ) & incident_c(X,W1) ) ).
fof(sum_parts,axiom, ! [C,K1,K2] : ( C = sum(K1,K2) => ( part_of(K1,C) & part_of(K2,C) ) ) ).
fof(disjoint_union_no_end_split,conjecture, ! [S,X,V1,V2,M,D1,D2] : ~ ( ! [Z] : ( incident_c(Z,S) <=> ( incident_c(Z,V1) | incident_c(Z,V2) ) ) & ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) & end_point(X,S) & incident_c(X,V1) & meet(M,D1,D2) & V1 = sum(D1,D2) ) ).
