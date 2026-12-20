% An end point of a curve that lies on a part of the curve is an end point of that part.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(end_point_inherited,conjecture, ! [A,B,P] : ( ( part_of(B,A) & end_point(P,A) & incident_c(P,B) ) => end_point(P,B) ) ).
