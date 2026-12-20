% If B1 and B2 meet at Q and an end point of B1 is not on B2, then Q is their only common point.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(meet_single_common_point,conjecture, ! [B1,B2,Q,P0,Z] : ( ( meet(Q,B1,B2) & end_point(P0,B1) & ~ incident_c(P0,B2) & incident_c(Z,B1) & incident_c(Z,B2) ) => Z = Q ) ).
