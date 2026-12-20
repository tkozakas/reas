%% VUMIFInfMagistrinis.cls — VU MIF Informatics master's thesis class (English edition).
%% Based on the LIKS Lithuanian master's thesis template
%% (https://github.com/LIKS/course_work_template_vu_mif_cs1).
%% Title-page layout and command naming follow the MIF research-work template
%% (VUMIFTemplateClass.cls, 2024).
%% License: CC BY 4.0 (http://creativecommons.org/licenses/by/4.0/).

\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{VUMIFInfMagistrinis}[2026/06/06 VU MIF Informatics master's thesis class, English]
\LoadClass[12pt, a4paper]{article}
\RequirePackage{LTPlius}

\RequirePackage{fontspec}
% TeX Gyre Termes = Times New Roman equivalent (STRUCTURE allows Palemonas or TNR).
\setmainfont[
    Ligatures=TeX,
    Extension=.otf,
    UprightFont=*-regular,
    BoldFont=*-bold,
    ItalicFont=*-italic,
    BoldItalicFont=*-bolditalic,
]{texgyretermes}

\RequirePackage{setspace}

% Margins per STRUCTURE: left 3 cm, right 1.5 cm, top/bottom 2 cm.
\RequirePackage[
    left=3cm,
    top=2cm,
    right=1.5cm,
    bottom=2cm,
    footskip=0.6cm,
]{geometry}

\sloppy
\RequirePackage[titles]{tocloft}
\RequirePackage{fancyhdr}
\setlength{\headheight}{14.5pt}
\pagestyle{fancy}

% Page number bottom-right; no header/footer rules.
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}
\lhead{}\chead{}\rhead{}
\lfoot{}\cfoot{}\rfoot{\thepage}

% Silence harmless caption-package warning about the unsupported article class.
\RequirePackage{silence}
\WarningFilter{caption}{Unsupported document class}

\RequirePackage{caption}
\captionsetup*[table]{labelsep=period, name=Table}
\captionsetup*[figure]{labelsep=period, name=Fig}

% -------------------------------------------------------------------
% Title-page metadata commands
% -------------------------------------------------------------------
\newcommand{\university}[1]{\def\@university{#1}}
\newcommand{\faculty}[1]{\def\@faculty{#1}}
\newcommand{\studyprogramme}[1]{\def\@studyprogramme{#1}}
\newcommand{\worktype}[1]{\def\@worktype{#1}}
\newcommand{\worktitle}[1]{\def\@worktitle{#1}}
\newcommand{\secondworktitle}[1]{\def\@secondworktitle{#1}}
\newcommand{\workauthor}[1]{\def\@workauthor{#1}}
\newcommand{\secondauthor}[1]{\def\@secondauthor{#1}}
\newcommand{\supervisor}[1]{\def\@supervisor{#1}}
\newcommand{\reviewer}[1]{\def\@reviewer{#1}}

% Paragraph indent 1 cm (per STRUCTURE).
\setlength{\parindent}{1cm}

% trad-alpha produces [Aut00] identifiers, matching STRUCTURE Appendix 3.
\RequirePackage[
    alldates=iso,
    seconds=true,
    autolang=langname,
    backend=biber,
    sortcites=true,
    style=trad-alpha,
    abbreviate=true,
    minalphanames=3,
    maxalphanames=3,
    maxnames=9,
    minnames=4,
]{biblatex}
\RequirePackage[autostyle=true]{csquotes}

% Shrink and raise the "+" sign that appears with more than three authors.
\renewcommand*{\labelalphaothers}{\textsuperscript{+}}

\DefineBibliographyStrings{english}{%
    in        = {in},
    urlfrom   = {online access},
    urlseen   = {viewed},
}

% Hyperlinks for TOC entries, \ref, citations and URLs. Loaded after biblatex
% and csquotes so it can hook into them. PDF metadata is set in \maketitle
% from the title-page fields.
\RequirePackage[
    hidelinks,
    linktoc=all,
    bookmarksnumbered=true,
    pdfusetitle=false,
]{hyperref}

% -------------------------------------------------------------------
% Title-page layout (STRUCTURE Appendix 1)
% -------------------------------------------------------------------

\newcommand{\@checkifdefined}[2]{%
    \@ifundefined{#1}{\PackageError{VUMIF}{#2}{Add the missing command.}}{}%
}

\renewcommand\maketitle{\begin{titlepage}%
    \@checkifdefined{@studyprogramme}{Missing \protect\studyprogramme.}
    \@checkifdefined{@worktype}{Missing \protect\worktype.}
    \@checkifdefined{@worktitle}{Missing \protect\worktitle.}
    \@checkifdefined{@workauthor}{Missing \protect\workauthor.}
    \@checkifdefined{@supervisor}{Missing \protect\supervisor.}
    ~
    \begin{center}
        {\setstretch{1.3}\large
            \MakeUppercase{\@university} \\
            \MakeUppercase{\@faculty} \\
            \MakeUppercase{\@studyprogramme}\par}

        \null\vfil
        \vskip 2.5cm
        {\singlespacing \LARGE \textbf{\@worktitle} \par}
        \vskip 0.4cm
        {\singlespacing \Large \textbf{\@secondworktitle} \par}
        \vskip 0.8cm
        {\large \@worktype}
    \end{center}

    \vskip 3cm
    \begin{flushright}
        \large
        \singlespacing
        \begin{tabular}[t]{l l}
            Author:       &\; \@workauthor \\
            \@ifundefined{@secondauthor}{}{%
                              &\; \@secondauthor \\}
            Supervisor:   &\; \@supervisor \\
            \@ifundefined{@reviewer}{}{%
            Reviewer:     &\; \@reviewer \\}
        \end{tabular}
    \end{flushright}
    \vskip 2.5cm

    \begin{center}
        {\singlespacing \@date \par}
    \end{center}\par
    \@thanks
    \vfil\null
    \end{titlepage}%
    % STRUCTURE: title page is unnumbered, first numbered page is 2.
    \setcounter{page}{2}%
    \global\let\@outputtitle\relax
    \global\let\thanks\relax
    \global\let\maketitle\relax
    \global\let\@thanks\@empty
    \global\let\@date\@empty
    \global\let\@university\@empty
    \global\let\@faculty\@empty
    \global\let\@studyprogramme\@empty
    \global\let\@worktype\@empty
    \global\let\@worktitle\@empty
    \global\let\@secondworktitle\@empty
    \global\let\@workauthor\@empty
    \global\let\@secondauthor\@empty
    \global\let\@supervisor\@empty
    \global\let\@reviewer\@empty
    \global\let\title\relax
    \global\let\date\relax
    \global\let\and\relax
    \global\let\worktitle\relax
    \global\let\secondworktitle\relax
    \global\let\workauthor\relax
    \global\let\supervisor\relax
    \global\let\reviewer\relax
    \global\let\@checkifdefined\relax
    \setcounter{footnote}{0}%
    \onehalfspacing
}

% Unnumbered headings: in the TOC, or not.
\newcommand{\sectionnonum}[1]{%
    \section*{#1}%
    \addcontentsline{toc}{section}{#1}%
}
\newcommand{\sectionnonumnocontent}[1]{%
    \section*{#1}%
}

\renewcommand\tableofcontents{%
    % Force the heading regardless of the active polyglossia language.
    \renewcommand{\contentsname}{Table of Contents}%
    \begin{singlespacing}%
        \section*{\rm\normalsize\centering\contentsname
        \@mkboth{%
            \MakeUppercase\contentsname}{\MakeUppercase\contentsname}}%
        \@starttoc{toc}%
    \end{singlespacing}%
    \newpage%
}

% Tight dot leader; section lines render with leaders running to the number.
\renewcommand{\@dotsep}{1}
\renewcommand\l@section[2]{%
    \ifnum \c@tocdepth >\z@
        \addpenalty\@secpenalty
        \addvspace{0em \@plus\p@}
        \setlength\@tempdima{1.5em}%
        \begingroup
            \parindent \z@ \rightskip \@pnumwidth
            \parfillskip -\@pnumwidth
            \leavevmode {%
                \advance\leftskip\@tempdima
                \hskip -\leftskip
                #1}\nobreak\
            \leaders\hbox{$\m@th\mkern \@dotsep mu\hbox{.}\mkern \@dotsep mu$}
            \hfil \nobreak\hb@xt@\@pnumwidth{\hss #2}\par
        \endgroup
    \fi
}

% Each chapter starts on a new page (STRUCTURE).
\renewcommand{\section}{%
    \cleardoublepage%
    \@startsection {section}{1}{\z@}%
        {-3.5ex \@plus -1ex \@minus -.2ex}%
        {2.3ex \@plus.2ex}%
        {\normalfont\Large\bfseries}%
}

% Appendix sections.
\renewcommand{\appendix}{%
    \renewcommand{\section}{%
        \cleardoublepage%
        \secdef\@Appendix\@sAppendix%
    }%
    \makeatletter
    \addtocontents{toc}{\def\string\@dotsep{1000}}
    \makeatother
    \setcounter{section}{0}%
    \renewcommand{\thesection}{Appendix \arabic{section}.}%
}

\def\@Appendix[#1]#2{%
    \refstepcounter{section}%
    \cftaddtitleline{toc}{section}{Appendix \arabic{section}}{}
    {\large\bfseries\appendixname\ \thesection\par
     #2\par}%
    \sectionmark{#1}\vspace{\baselineskip}%
    \footnotesize
}

\def\@sAppendix#1{%
    {\flushright\large\bfseries\appendixname\par
     \centering#1\par}%
    \vspace{\baselineskip}%
    \footnotesize
}

% Fourth-level sectioning.
\newcommand{\subsubsubsection}{\subsubparagraph}
\makeatletter
\renewcommand\subsubsubsection{\@startsection{paragraph}{4}{0ex}{-3.25ex plus -1ex minus
-0.2ex}{1.5ex plus 0.2ex}{\normalfont\normalsize\bfseries}}
\makeatother

\stepcounter{secnumdepth}
\stepcounter{tocdepth}
\renewcommand{\paragraph}{\subparagraph}

\makeatletter
    \renewcommand*\l@subsection{\@dottedtocline{2}{0.1cm}{0.87cm}}
    \renewcommand*\l@subsubsection{\@dottedtocline{3}{0.8cm}{1.22cm}}
    \renewcommand*\l@paragraph{\@dottedtocline{4}{1.5cm}{1.52cm}}
\makeatother

\newcommand\keywords[1]{%
    \par \bigskip \par
    \noindent \textbf{Keywords:}\; \textbf{#1}
}
\newcommand\raktiniaizodziai[1]{%
    \par \bigskip \par
    \noindent \textbf{Raktiniai žodžiai:}\; \textbf{#1}
}
