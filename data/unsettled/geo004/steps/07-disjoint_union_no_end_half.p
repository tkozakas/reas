% If S consists of the points of two disjoint curves V1, V2, no end point of S lies on a part W1
% of V1 whose common points with another part W2 of V1 are all end points of W2.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(disjoint_union_no_end_half,conjecture, ! [S,X,V1,V2,W1,W2] : ~ ( ! [Z] : ( incident_c(Z,S) <=> ( incident_c(Z,V1) | incident_c(Z,V2) ) ) & ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) & end_point(X,S) & incident_c(X,V1) & part_of(W1,V1) & part_of(W2,V1) & ! [Z] : ( ( incident_c(Z,W1) & incident_c(Z,W2) ) => end_point(Z,W2) ) & incident_c(X,W1) ) ).
