DOC := magistrinis
SUBMITPDF := KozakasTomasMRW-III_2027.pdf

.PHONY: all slides watch open submit clean distclean

all:
	latexmk $(DOC).tex

slides:
	latexmk slides.tex

watch:
	latexmk -pvc $(DOC).tex

open: all
	@open .build/$(DOC).pdf 2>/dev/null || xdg-open .build/$(DOC).pdf

# VU submission file name: SurnameName, work type, year.
submit: all
	cp .build/$(DOC).pdf $(SUBMITPDF)
	@echo "Wrote $(SUBMITPDF)"

clean:
	latexmk -c

distclean:
	latexmk -C
	rm -rf .build
	rm -f $(SUBMITPDF)
