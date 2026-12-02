dnl Process this file with autoconf to produce a configure script.
AC_PREREQ([2.69])
AC_INIT([jetson-tev-cluster-whitepaper], [0.2], [franklin@bitsmasher.net])
AC_CONFIG_MACRO_DIR([aclocal/latex-m4])
AC_CONFIG_AUX_DIR([config])
AM_INIT_AUTOMAKE([foreign])

AC_CONFIG_COMMANDS([franklin-build],
  [echo "(⊃｡•́‿•̀｡)⊃━⭑･ﾟﾟ･*:༅｡.｡༅:*ﾟ:*:✼✿ Configuring for $mypkgname ☽༓･*˚⁺‧͙"],
  [mypkgname=$PACKAGE_NAME])

dnl Core LaTeX toolchain checks (via aclocal/latex-m4)
AC_PROG_LATEX
AC_PROG_PDFLATEX
AC_PROG_BIBTEX
AC_PROG_KPSEWHICH
AC_LATEX_CLASS_ARTICLE
AC_LATEX_PACKAGE_AMSMATH
AC_LATEX_PACKAGE_FONTENC
AC_LATEX_PACKAGE([pgfplots], [article], [pgfplots])
AS_IF([test "x$pgfplots" = "xno"], [
  AC_MSG_ERROR([LaTeX package pgfplots is required to render the Results graphs])
])

dnl Build automation and visual QA utilities (per n0ctilucent/latex-tips)
AC_PATH_PROG([LATEXMK], [latexmk])
AS_IF([test -z "$LATEXMK"], [
  AC_MSG_ERROR([latexmk is required to build the PDF white paper])
])

AC_PATH_PROG([PDFTOPPM], [pdftoppm])
AS_IF([test -z "$PDFTOPPM"], [
  AC_MSG_WARN([pdftoppm not found; 'make preview' PNG rendering will be unavailable])
])

AC_PATH_PROG([PANDOC], [pandoc])
AS_IF([test -z "$PANDOC"], [
  AC_MSG_NOTICE([pandoc not found; optional 'make html' export will be unavailable])
])

AC_CONFIG_FILES([
  Makefile
])

AC_OUTPUT
