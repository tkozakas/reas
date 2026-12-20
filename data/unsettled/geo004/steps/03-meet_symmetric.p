% If two curves meet at a point, they also meet at it in the other order.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(meet_symmetric,conjecture, ! [P,C,C1] : ( meet(P,C,C1) => meet(P,C1,C) ) ).
