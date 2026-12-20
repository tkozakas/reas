# XeLaTeX is required by polyglossia and the Palemonas font.
$pdf_mode = 5;

$xelatex = 'xelatex -synctex=1 -interaction=nonstopmode -file-line-error -output-directory=%O %S';

$bibtex_use = 2;

$out_dir = '.build';

$preview_continuous_mode = 0;
