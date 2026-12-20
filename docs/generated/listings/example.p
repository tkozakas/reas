% astro_van
fof(h1, axiom, p_Chevrolet(c_luminaAPV)).
fof(h2, axiom, ((p_Chevrolet(c_astro)) & (p_Van(c_astro)))).
fof(h3, axiom, (! [V_x] : ((p_Chevrolet(V_x)) => (((p_Car(V_x)) <~> (p_Van(V_x))))))).
fof(c, conjecture, p_Van(c_astro)).
