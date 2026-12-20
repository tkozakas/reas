% Both summands of a sum are parts of it.
% Uses no lemmas.
include('Axioms/GEO004+0.ax').
fof(sum_parts,conjecture, ! [C,K1,K2] : ( C = sum(K1,K2) => ( part_of(K1,C) & part_of(K2,C) ) ) ).
