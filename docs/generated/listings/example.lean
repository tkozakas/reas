open Classical

theorem thm_astro_van (U : Type) [Nonempty U]
    (Car Chevrolet Van : U → Prop)
    (k_astro k_luminaAPV : U)
    (h1 : Chevrolet k_luminaAPV)
    (h2 : ((Chevrolet k_astro) ∧ (Van k_astro)))
    (h3 : (∀ x : U, ((Chevrolet x) → ((((Car x) ∧ ¬ (Van x)) ∨ (¬ (Car x) ∧ (Van x))))))) :
    Van k_astro := by
<PROOF>
