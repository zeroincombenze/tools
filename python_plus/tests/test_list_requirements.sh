#! /bin/bash
# -*- coding: utf-8 -*-
# Regression tests
#
# Based on template 2.1.1
[ $BASH_VERSINFO -lt 4 ] && echo "This script $0 requires bash 4.0+!" && exit 4
READLINK=$(which readlink 2>/dev/null)
export READLINK
THIS=$(basename "$0")
TDIR=$(readlink -f $(dirname $0))
ME=$(readlink -e $0)
if [[ -d $HOME/devel || -z $HOME_DEVEL || ! -d $HOME_DEVEL ]]; then
  [[ -d $HOME/odoo/devel ]] && HOME_DEVEL="$HOME/odoo/devel" || HOME_DEVEL="$HOME/devel"
fi
PYPATH=""
[[ $(basename $PWD) == "tests" && $(basename $PWD/../..) == "build" ]] && PYPATH="$(dirname $PWD)"
[[ $(basename $PWD) == "tests" && $(basename $PWD/../..) == "build" && -d $PWD/../scripts ]] && PYPATH="$PYPATH $(readlink -f $PWD/../scripts)"
x=$ME; while [[ $x != $HOME && $x != "/" && ! -d $x/lib && ! -d $x/bin && ! -d $x/pypi ]]; do x=$(dirname $x); done
[[ -d $x/pypi ]] && PYPATH="$PYPATH $x/pypi"
[[ -d $x/pypi/z0lib ]] && PYPATH="$PYPATH $x/pypi/z0lib"
[[ -d $x/pypi/z0lib/z0lib ]] && PYPATH="$PYPATH $x/pypi/z0lib/z0lib"
[[ -d $x/tools ]] && PYPATH="$PYPATH $x/tools"
[[ -d $x/tools/z0lib ]] && PYPATH="$PYPATH $x/tools/z0lib"
[[ -d $x/bin ]] && PYPATH="$PYPATH $x/bin"
[[ -d $x/lib ]] && PYPATH="$PYPATH $x/lib"
[[ -d $HOME_DEVEL/venv/bin ]] && PYPATH="$PYPATH $HOME_DEVEL/venv/bin"
[[ -d $HOME_DEVEL/../tools ]] && PYPATH="$PYPATH $(readlink -f $HOME_DEVEL/../tools)"
[[ $TRAVIS_DEBUG_MODE -ge 8 ]] && echo "PYPATH=$PYPATH"
for d in $TDIR $PYPATH /etc; do
  if [[ -e $d/z0librc ]]; then
    . $d/z0librc
    Z0LIBDIR=$(readlink -e $d)
    break
  fi
done
[[ -z "$Z0LIBDIR" ]] && echo "Library file z0librc not found in <$PYPATH>!" && exit 72
[[ $TRAVIS_DEBUG_MODE -ge 8 ]] && echo "Z0LIBDIR=$Z0LIBDIR"
TESTDIR=$(findpkg "" "$TDIR . .." "tests")
[[ $TRAVIS_DEBUG_MODE -ge 8 ]] && echo "TESTDIR=$TESTDIR"
RUNDIR=$(readlink -e $TESTDIR/..)
[[ $TRAVIS_DEBUG_MODE -ge 8 ]] && echo "RUNDIR=$RUNDIR"
Z0TLIBDIR=$(findpkg z0testrc "$PYPATH" "zerobug")
[[ -z "$Z0TLIBDIR" ]] && echo "Library file z0testrc not found!" && exit 72
. $Z0TLIBDIR
Z0TLIBDIR=$(dirname $Z0TLIBDIR)
[[ $TRAVIS_DEBUG_MODE -ge 8 ]] && echo "Z0TLIBDIR=$Z0TLIBDIR"

# DIST_CONF=$(findpkg ".z0tools.conf" "$PYPATH")
# TCONF="$HOME/.z0tools.conf"
CFG_init "ALL"
link_cfg_def
link_cfg $DIST_CONF $TCONF
[[ $TRAVIS_DEBUG_MODE -ge 8 ]] && echo "DIST_CONF=$DIST_CONF" && echo "TCONF=$TCONF"
get_pypi_param ALL
RED="\e[1;31m"
CYAN="\e[1;36m"
GREEN="\e[1;32m"
CLR="\e[0m"

__version__=2.1.3


test_01() {
    pyver=$(python --version 2>&1 | grep "Python" | grep --color=never -Eo "[23]\.[0-9]+" | head -n1)
    RES=$(list_requirements.py -V 2>&1)
    # test_result "list_requirements -V" "$__version__" "$RES"
    #
    TRES="asn1crypto certifi cryptography idna pyasn1 pyOpenSSL urllib3"
    RES=$(list_requirements.py -qStpython -s ' ')
    test_result "list_requirements -qStpython" "$TRES" "$RES"
    #
    TRES="arcangelo astroid Click configparser coverage docopt docutils flake8 future GitPython isort lazy_object_proxy lxml MarkupSafe mccabe mock pbr polib pycodestyle pycparser pyflakes Pygments pylint pylint-mccabe pylint-odoo pylint-plugin-utils pyserial pytest python-magic pytz PyWebDAV PyYAML QUnitSuite restructuredtext_lint rfc3986 setuptools simplejson six translators unittest2 websocket-client whichcraft wrapt z0bug_odoo zerobug"
    RES=$(list_requirements.py -qTtpython -s ' ')
    test_result "list_requirements -qTtpython" "$TRES" "$RES"
    #
    TRES="clodoo odoorpc oerplib3"
    RES=$(list_requirements.py -qRtpython -s ' ')
    test_result "list_requirements -qRtpython" "$TRES" "$RES"
    #
    if [[ $pyver =~ ^2\. ]]; then
        TRES="build-essential expect-dev libffi-dev libpq-dev libssl-dev libxml2-dev libxslt1-dev python-dev python-setuptools python3 python3-lxml zlib1g-dev"
    else
        TRES="build-essential expect-dev libffi-dev libpq-dev libssl-dev libxml2-dev libxslt1-dev python-dev python-setuptools python3-lxml python3.10-dev zlib1g-dev"
    fi
    RES=$(list_requirements.py -qSTRtbin -s ' ')
    test_result "list_requirements -qSTRtbin" "$TRES" "$RES"
    #
    TRES="libcups2-dev"
    RES=$(list_requirements.py -qtbin -jpycups -s ' ')
    test_result "list_requirements -qtbin -jpycups" "$TRES" "$RES"
}

test_02() {
    TRES="Babel,chardet,configparser,decorator,docutils,future,gevent,html2text,Jinja2,lessc,lxml,Mako,num2words,numpy,odoo_score,passlib,Pillow,psutil,psycogreen,psycopg2-binary,pydot,pyparsing,pyPDF2,pyserial,python-dateutil,python-ldap,python-plus,python-stdnum,pytz,reportlab,simplejson,six,vatnumber,Werkzeug"
    RES=$(list_requirements.py -B -b12.0 -qtpython)
    test_result "list_requirements -B -b12.0 -qtpython" "$TRES" "$RES"
    #
    TRES="arcangelo astroid Babel chardet Click clodoo configparser coverage decorator docopt docutils flake8 future gevent GitPython html2text isort Jinja2 lazy_object_proxy lessc lxml Mako MarkupSafe mccabe mock num2words numpy odoo_score odoorpc oerplib3 passlib pbr Pillow polib psutil psycogreen psycopg2-binary pycodestyle pycparser pydot pyflakes Pygments pylint pylint-mccabe pylint-odoo pylint-plugin-utils pyparsing pyPDF2 pyserial pytest python-dateutil python-ldap python-magic python-plus python-stdnum pytz PyWebDAV3 PyYAML QUnitSuite reportlab restructuredtext_lint rfc3986 setuptools simplejson six translators unittest2 vatnumber websocket-client Werkzeug whichcraft wrapt z0bug_odoo zerobug"
    RES=$(list_requirements.py -BTR -b12.0 -qtpython -s ' ')
    test_result "list_requirements -BTR -b12.0 -qtpython" "$TRES" "$RES"
    #
    TRES="arcangelo asn1crypto astroid certifi Click clodoo configparser coverage cryptography docopt docutils flake8 future GitPython idna isort lazy_object_proxy lxml MarkupSafe mccabe mock odoorpc oerplib3 pbr polib pyasn1 pycodestyle pycparser pyflakes Pygments pylint pylint-mccabe pylint-odoo pylint-plugin-utils pyOpenSSL pyserial pytest python-magic pytz PyWebDAV3 PyYAML QUnitSuite restructuredtext_lint rfc3986 setuptools simplejson six translators unittest2 urllib3 websocket-client whichcraft wrapt z0bug_odoo zerobug"
    RES=$(list_requirements.py -TRS -b12.0 -qtpython -s ' ')
    test_result "list_requirements -TRS -b12.0 -qtpython" "$TRES" "$RES"
    #
    TRES="Babel chardet decorator gevent html2text Jinja2 lessc Mako num2words numpy odoo_score passlib Pillow psutil psycogreen psycopg2-binary pydot pyparsing pyPDF2 python-dateutil python-ldap python-plus python-stdnum reportlab six vatnumber Werkzeug"
    RES=$(list_requirements.py -BX -b12.0 -qtpython -s ' ')
    test_result "list_requirements -BX -b12.0 -qtpython" "$TRES" "$RES"
}

test_03() {
    TRES="arcangelo,astroid,Click,configparser,coverage,docopt,docutils,flake8,future,GitPython,isort,lazy_object_proxy,lxml,MarkupSafe,mock,pbr,polib,pycodestyle,pycparser,pyflakes,Pygments,pylint,pylint-mccabe,pylint-odoo,pylint-plugin-utils,pyserial,pytest,python-magic,pytz,PyWebDAV,PyYAML,QUnitSuite,requests,restructuredtext_lint,rfc3986,setuptools,simplejson,six,unittest2,websocket-client,whichcraft,wrapt,z0bug_odoo,zerobug"
    RES=$(list_requirements.py -b10.0 -tpython -T)
    test_result "list_requirements -b10.0 -tpython -T" "$TRES" "$RES"
    #
    TRES="asn1crypto,Babel==2.3.4,certifi,chardet,configparser,'cryptography>=2.2.2,<3.4',decorator==3.4.0,docutils==0.16,future,gdata==2.0.18,gevent==1.0.2,html2text,idna,Jinja2==2.7.3,'lxml>=3.3.5,<=3.4.1','Mako>=1.0.4','num2words<=0.5',numpy,odoo_score==1.0.1,passlib==1.6.2,Pillow==3.4.1,psutil==4.3.1,psycogreen==1.0,'psycopg2-binary>=2.5.4,<2.8.0',pyasn1,pydot==1.2.3,'pyOpenSSL>=16.2.0,<19.0',pyparsing==2.0.3,pyPdf==1.13,pyserial==2.7,Python-Chart==1.39,python-dateutil==2.5.3,python-ldap==2.4.19,python-openid==2.2.5,python-plus,'python-stdnum>=1.8.1','pytz>=2014.10','reportlab<4.0',simplejson==3.5.3,six==1.9.0,urllib3,vatnumber==1.2,Werkzeug==0.9.6"
    RES=$(list_requirements.py -b8.0 -tpython -BSP)
    test_result "list_requirements -b8.0 -tpython -BSP" "$TRES" "$RES"
    #
    TRES="asn1crypto,Babel==2.3.4,certifi,chardet,configparser,'cryptography>=2.2.2,<3.4',decorator==4.0.10,docutils==0.16,future,'gevent>=1.1.2,<1.3.0',html2text,idna,Jinja2==2.10.1,'lessc>=3.0.0','lxml>=3.5.0,<=3.6.4','Mako>=1.0.4','num2words<=0.5',numpy,'odoo_score>=2.0.0',passlib==1.6.5,Pillow==3.4.1,psutil==4.3.1,psycogreen==1.0,'psycopg2-binary>=2.7.4',pyasn1,pydot==1.2.3,'pyOpenSSL>=16.2.0,<19.0',pyparsing==2.1.10,pyPdf==1.13,'pyserial>=3.1.1',Python-Chart==1.39,python-dateutil==2.5.3,python-ldap==2.4.27,python-openid==2.2.5,python-plus,'python-stdnum>=1.8.1','pytz>=2016.7','reportlab<4.0','simplejson>=3.5.3','six>=1.10.0',urllib3,vatnumber==1.2,'Werkzeug>=0.11.11,<=0.11.15'"
    RES=$(list_requirements.py -b10.0 -tpython -BSP)
    test_result "list_requirements -b10.0 -tpython -BSP" "$TRES" "$RES"
    #
    TRES="asn1crypto,'Babel>=2.3.4,<=2.9.1',certifi,'chardet<3.1',configparser,'cryptography>=2.6.1,<38.0','decorator>=4.0.10',docutils==0.16,future,'gevent>=1.5.0,<=21.12.0',html2text,idna,Jinja2==2.10.1,'lessc>=3.0.0','lxml>=4.2.3,<=4.6.5','Mako>=1.0.4','num2words>=0.5',numpy,'odoo_score>=2.0.0','passlib>=1.6.5','Pillow>=6.1.0,<=6.2.0','psutil>=4.3.1',psycogreen==1.0,'psycopg2-binary>=2.8.3',pyasn1,'pydot>=1.2.3,<2','pyOpenSSL>=16.2.0,<19.0',pyparsing==2.1.10,'pyPDF2<2.0','pyserial>=3.1.1',python-dateutil==2.5.3,'python-ldap>=3.0.0,<3.1.0',python-plus,'python-stdnum>=1.8.1','pytz>=2016.7','reportlab<4.0','simplejson>=3.5.3','six>=1.10.0','urllib3<1.25',vatnumber==1.2,Werkzeug==0.14.1"
    RES=$(list_requirements.py -b12.0 -tpython -BSP)
    test_result "list_requirements -b12.0 -tpython -BSP" "$TRES" "$RES"
    #
    TRES="asn1crypto,'Babel>=2.6.0,<=2.9.1',certifi,'chardet<5',configparser,'cryptography>38.0.2,<39','decorator>=4.0.10','docutils>=0.16',future,'gevent>=21.8.0,<22.0',html2text,idna,Jinja2==3.1.2,'lessc>=3.0.0',lxml==4.9.2,'Mako>=1.0.4','matplotlib>=3.9.0','num2words>=0.5',numpy,'odoo_score>=2.0.0','passlib>=1.7.0','pdfplumber<0.10.2','Pillow>=6.2.1,<13',polib,'psutil>=4.3.1',psycogreen==1.0,'psycopg2-binary>=2.8.3',pyasn1,'pydot>=1.2.3,<2','pyOpenSSL>=21.0.0,<23.0',pyparsing==2.1.10,'pyPDF2<3.0','pyserial>=3.1.1','python-dateutil>=2.5.3','python-ldap>=3.1.0,<=3.4.4',python-plus,'python-stdnum>=1.8.1','pytz>=2016.7','qrcode>=5.3','reportlab>=3.3.0,<5','simplejson>=3.5.3','six>=1.10.0','urllib3<1.27','Werkzeug>=2.0.0,<3.1.0','zeep>=4.0.0,<5.0'"
    RES=$(list_requirements.py -b16.0 -tpython -BSP)
    test_result "list_requirements -b16.0 -tpython -BSP" "$TRES" "$RES"
}

test_04() {
    # Python packages required by OCA modules: missing them, Odoo serves no static file
    local MANIFEST=$(mktemp --suffix=.py)
    echo "{'external_dependencies': {'python': ['fs', 'jwt', 'oauthlib', 'zpl2']}}" >$MANIFEST
    TRES="fs==0.5.4,'oauthlib<3.1.1','PyJWT<2.0','zpl2>=1.1'"
    RES=$(list_requirements.py -b9.0 -tpython -P -m $MANIFEST)
    test_result "list_requirements -b9.0 -tpython -P -m MANIFEST" "$TRES" "$RES"
    #
    TRES="'fs>=2.4.0','oauthlib>=3.1.0','PyJWT>=1.7.1','zpl2>=1.1'"
    RES=$(list_requirements.py -b16.0 -tpython -P -m $MANIFEST)
    test_result "list_requirements -b16.0 -tpython -P -m MANIFEST" "$TRES" "$RES"
    #
    TRES="fs,oauthlib,PyJWT,zpl2"
    RES=$(list_requirements.py -b9.0 -tpython -m $MANIFEST)
    test_result "list_requirements -b9.0 -tpython -m MANIFEST" "$TRES" "$RES"
    rm -f $MANIFEST
}

Z0BUG_setup() {
    chmod -c +x $RUNDIR/scripts/list_requirements.py
    build_cmd $RUNDIR/scripts/list_requirements.py
}

Z0BUG_teardown() {
    :
}


Z0BUG_init
parseoptest -l$TESTDIR/test_python_plus.log "$@"
sts=$?
[[ $sts -ne 127 ]] && exit $sts
for p in z0librc odoorc travisrc zarrc z0testrc; do
  if [[ -f $RUNDIR/$p ]]; then
    [[ $p == "z0librc" ]] && Z0LIBDIR="$RUNDIR" && source $RUNDIR/$p
    [[ $p == "odoorc" ]] && ODOOLIBDIR="$RUNDIR" && source $RUNDIR/$p
    [[ $p == "travisrc" ]] && TRAVISLIBDIR="$RUNDIR" && source $RUNDIR/$p
    [[ $p == "zarrc" ]] && ZARLIB="$RUNDIR" && source $RUNDIR/$p
    [[ $p == "z0testrc" ]] && Z0TLIBDIR="$RUNDIR" && source $RUNDIR/$p
  fi
done



UT1_LIST=
UT_LIST=""
[[ "$(type -t Z0BUG_setup)" == "function" ]] && Z0BUG_setup
Z0BUG_main_file "$UT1_LIST" "$UT_LIST"
sts=$?
[[ "$(type -t Z0BUG_teardown)" == "function" ]] && Z0BUG_teardown
exit $sts
