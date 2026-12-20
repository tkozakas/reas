% If S consists of the points of two disjoint curves V1, V2, no end point of S lies on V1.
% Uses disjoint_union_no_end_split and curve_splits only; the TPTP axioms are left out on
% purpose to keep the search small.
fof(disjoint_union_no_end_split,axiom, ! [S,X,V1,V2,M,D1,D2] : ~ ( ! [Z] : ( incident_c(Z,S) <=> ( incident_c(Z,V1) | incident_c(Z,V2) ) ) & ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) & end_point(X,S) & incident_c(X,V1) & meet(M,D1,D2) & V1 = sum(D1,D2) ) ).
fof(curve_splits,axiom, ! [V1] : ? [M,D1,D2] : ( meet(M,D1,D2) & V1 = sum(D1,D2) ) ).
fof(disjoint_union_no_end,conjecture, ! [S,X,V1,V2] : ~ ( ! [Z] : ( incident_c(Z,S) <=> ( incident_c(Z,V1) | incident_c(Z,V2) ) ) & ! [Z] : ~ ( incident_c(Z,V1) & incident_c(Z,V2) ) & end_point(X,S) & incident_c(X,V1) ) ).
