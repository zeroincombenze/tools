==============
wok_code 2.1.3
==============



|Maturity| |license gpl|



Overview
========

Various tools at your fingertips.

The available tools are:

* cvt_csv_2_rst.py: convert csv file into rst file
* cvt_csv_2_xml.py: convert csv file into xml file
* cvt_script: parse bash script and convert to meet company standard
* gen_readme.py: generate documentation files, mainly README.rst
* odoo_dependency.py: show odoo dependencies and/or Odoo module tree
* odoo_translation.py: manage Odoo translation
* please: developer shell
* wget_odoo_repositories.py: get repository names from github.com



Usage
=====

::

    usage: please [-h] [-H PATH] [-n] [-Q FILE] [-q] [-v] [-V] [action]
    
    Zeroincombenze® developer shell.
    obj after action may be on of apache, cwd, python, z0bug, zerobug, travis
    
    positional arguments:
      action
    
    options:
      -h, --help            show this help message and exit
      -H, --home-devel PATH
                            Home devel directory
      -n, --dry-run         do nothing (dry-run)
      -Q, --tools-config FILE
                            Configuration file
      -q, --quiet           silent mode
      -v, --verbose         verbose mode
      -V, --version         show program's version number and exit
    
    Help available issuing: please help ACTION
    © 2015-2023 by SHS-AV s.r.l.
    Author: antoniomaria.vigliotti@gmail.com
    Full documentation at: https://zeroincombenze-tools.readthedocs.io/
    



Action is one of:

* help
* build
* chkconfig
* config
* docs
* duplicate
* export MODULE DB
* import
* list
* lsearch
* publish
* push
* pythonhosted
* replace
* replica
* show
* status
* test
* translate MODULE DB
* version
* wep

*build*

    Build a tar file for current PYPI project

*chkconfig*

    Display various values of current project.

*config global|local*

    Set various parameter by edit with vim.
    Set various parameter editing with vim.
    Comments inside configuration file can aim to set values.

    Some variable are:

    * GBL_EXCLUDE=test_impex -> Module globally escluded by test because can fail locally
    * PYTHON_MATRIX="2.7 3.7" -> python version to use in tests

*docs*

    Prepare documentation to publish on readthedocs website (PYPI).
    Create / update README and index.html of Odoo module.
    Notice: README of repository history is tailored with last 60 days items;
    on README and index,html of module, history is tailored with last 180 days items;
    However max 12 items are added in README / index.html
    Summary showed to console are tailored with last 15 days.

*export MODULE DB [-bBRANCH]*

    Export po file of Odoo project.
    If current directory is a module directory you can use '.' (dot) for module name.

    To declare specific version use -b switch

*import MODULE DB*

    Import po file of Odoo project.

    To declare target version use \fB-b\fR switch

*publish docs|download|pypi|svg|testpypi*

    Publish documentation or package.

    * publish docs     -> publish generate docs to website (require system privileges)
    * publish download -> publish tarball to download (require system privileges)
        type \fBplease build\fR to generate tarball file
    * publish pypi     -> publish package to pypi website (from odoo user)
    * publish svg      -> publish test result svg file (require system privileges)
    * publish tar      -> write a tarball with package files

**Test hooks**

A module can declare commands to run around its test in ``readme/__manifest__.rst``::

    .. $set before_test before_test.sh
    .. $set after_test after_test.sh

* ``before_test``: run before the test starts
* ``after_test``: run at the end of the test, before the test database is dropped

The command is searched in the module ``tests/`` directory, then in PATH.



Getting started
===============


Prerequisites
-------------

Zeroincombenze(R) tools requires:

* Linux Centos 7/8 or Debian 9/10/11 or Ubuntu 16/18/20/22/24
* python 2.7+, some tools require python 3.7+, best python 3.9+
* bash 5.0+



Installation
------------

Current version via Git
~~~~~~~~~~~~~~~~~~~~~~~

::

    cd $HOME
    [[ ! -d ./tools ]] && git clone https://github.com/zeroincombenze/tools.git
    cd ./tools
    ./install_tools.sh -pUT
    source $HOME/devel/activate_tools



Upgrade
-------

Current version via Git
~~~~~~~~~~~~~~~~~~~~~~~

::

    cd ./tools
    ./install_tools.sh -pUT
    source $HOME/devel/activate_tools



ChangeLog History
-----------------

2.1.3 (2026-12-27)
~~~~~~~~~~~~~~~~~~

* [IMP] deploy_odoo: -A switch ignores the repositories enterprise, ridix, ridix-common
  and oca-pr (or pr-oca) if the configuration file name does not end with -ee.conf
* [IMP] deploy_odoo: -A switch writes oca-pr (or pr-oca) before the other repositories,
  just after Odoo, in the -ee.conf configuration file
* [FIX] deploy_odoo update: failed git pull was hidden and exit code was 0; now git
  message is shown, failed repositories are listed at the end and exit code is 1
* [FIX] deploy_odoo update: final table shows the repositories after pull
* [FIX] deploy_odoo update: -b switch with another branch did not checkout the branch
  and pulled it into the current one
* [FIX] deploy_odoo update: local changes are restored after pull; they are kept in git
  stash if there is a conflict or if the branch is changed
* [IMP] deploy_odoo update: only fast-forward pull, diverged repositories are reported
* [IMP] deploy_odoo update: warning for repositories which are symbolic links
* [NEW] deploy_odoo: action what lists the repositories that clone would use, extra
  repositories of -x switch included
* [FIX] deploy_odoo, wget_odoo_repositories: repository mgmtsystem removed, it is the old
  name of management-system
* [IMP] deploy_odoo: default branch is 20.0 for amend, clone, new-branch and what
* [NEW] deploy_odoo: -x enterprise clones the private repository odoo/enterprise via git
  protocol; it must be explicitly required, -x all does not include it
* [FIX] deploy_odoo: extra repository credit replaced by credit-control, maintainer
  removed because it does not exist, removed -x values without repositories
* [FIX] deploy_odoo: -T switch did not simulate git clone, remote branch was not found

2.1.2 (2026-12-24)
~~~~~~~~~~~~~~~~~~

* [IMP] deploy_odoo: new stage "unpushed" for clean repositories with commits to push
  or without remote branch; action unstaged lists them too
* [IMP] deploy_odoo: amend, clone, merge, new-branch and update are refused while
  Odoo is running on the same root path
* [FIX] deploy_odoo: infinite loop when path is outside user home and it is not in
  an Odoo root
* [FIX] run_odoo_debug: -I switch now updates the module list of the database
  before installing, so modules just added to addons_path are found
* [FIX] run_odoo_debug: python wrapper forwarded -i (import translation) as -I
  (install) and ignored -I and -l switches

2.1.1 (2026-09-12)
~~~~~~~~~~~~~~~~~~

* [IMP] deploy_odoo: -g switch now takes the git organizations, comma
  separated, to clone with git protocol instead of https
* [IMP] deploy_odoo: when -G is omitted, the default git organization
  (ODOO_GIT_ORGID, else oca) is now cloned via git protocol by default

2.1.0 (2026-07-10)
~~~~~~~~~~~~~~~~~~

* [IMP] run_odoo_debug: disable test on depending modules
* [FIX] gevent_port in run_odoo_debug.sh for Odoo 16+
* [FIX] Sometimes wrong db user was used
* [IMP] Install python2.7 in Ubuntu 26.04
* [IMP] Quality message on pypi packages
* [IMP] Quality message on pypi packages

2.0.23 (2025-08-14)
~~~~~~~~~~~~~~~~~~~

* [IMP] arcangelo became a pypi package
* [IMP] please install python: now can install python 3.12
* [FIX] please version does not add line at the end of file
* [FIX] please: best recognition of read-only repositories
* [FIX] please test: check on templates to use
* [FIX] No crash if invalid modules declaration
* [FIX] License declaration compatible with pypi

2.0.22 (2025-05-31)
~~~~~~~~~~~~~~~~~~~

* [FIX] arcangelo: sometimes wrong format .rst files
* [FIX] please translate: new algorithm
* [FIX] lint_2_compare: minor bug fixing
* [IMP] lint_2_compare: automatic detecting version from source path
* [IMP] run_odoo_debug: new -A switch
* [IMP] deploy_odoo: minor improvements
* [UPD] Esteem quality rate: new algorithm

2.0.21 (2025-04-26)
~~~~~~~~~~~~~~~~~~~

* [IMP] please translation: modified algorithm
* [FIX] run_odoo_debug: module replacements

2.0.20 (2025-03-01)
~~~~~~~~~~~~~~~~~~~

* [FIX] gen_readme.py: read-only repositories
* [FIX] gen_readme.py: new odoo14+ nomenclature
* [FIX] please: new odoo14+ nomenclature
* [FIX] run_odoo_debug: new odoo14+ nomenclature

2.0.19 (2025-03-01)
~~~~~~~~~~~~~~~~~~~

* [FIX] please python 3.9+
* [FIX] install_python_3_from_source.sh: fix bugs and improvements
* [FIX] ssh.py: store encrypted password
* [IMP] run_odoo_debug: now can replace modules
* [IMP] cvt_script executable
* [IMP] deploy_odooo: more improvements
* [IMP] please: minor improvements
* [IMP] please clen db: remove filestore directories too

2.0.18 (2024-07-10)
~~~~~~~~~~~~~~~~~~~

* [FIX] please python 3.9+
* [FIX] deploy_odoo update addons_path in config file
* [FIX] deploy_odoo update that requires checkout, requires -f switch
* [FIX] deploy_odoo default branch from repo in actions different from clone
* [IMP] deploy_odoo new action merge
* [IMP] deploy_odoo new action new-branch
* [IMP] deploy_odoo: new features on status
* [FIX] gen_readme now check for images value for marketplace
* [IMP] gen_readme now can use .jpg and .gif images
* [IMP] new pg_requirements.py
* [IMP] run_odoo_debug checks fro pg_requirements from __manifest__.rst
* [FIX] No more depends on os0
* [IMP] Python 3.6 deprecated

2.0.17 (2024-05-11)
~~~~~~~~~~~~~~~~~~~

* [FIX] odoo_translate.py various fixes
* [IMP] Log file of daemon process of test in tests/logs
* [IMP] run_odoo_debug: OCB repository does not search for other repositories
* [IMP] deploy_odoo now download empy repositories (to compatibility use --clean-empy-repo)

2.0.16 (2024-03-26)
~~~~~~~~~~~~~~~~~~~

* [FIX] odoo_translation.py: case correction
* [FIX] run_odoo_debug: sometimes crashes on OCB/addons modules
* [FIX] gen_readme.py: Odoo repository documentation
* [FIX] gen_readme.py: thumbnail figure
* [FIX] please docs: count assertions
* [FIX] please test: switch -K --no-ext-test
* [FIX] deploy_odoo: crash when clone existing directory
* [IMP] deploy_odoo: new switch --continue-after-error
* [FIX] deploy_odoo/wget_odoo_repositories: store github query in cache

2.0.15 (2024-02-17)
~~~~~~~~~~~~~~~~~~~

* [FIX] do_git_checkout_new_branch: ignore symbolic links
* [FIX] deploy_odoo: minor fixes
* [IMP] do_git_checkout_new_branch: oddo 17.0
* [IMP] deploy_odoo: new action amend
* [IMP] deploy_odoo: new switch to link repositories
* [IMP] deploy_odoo: removed deprecated switches
* [IMP] New repositories selection
* [IMP] arcangelo improvements: new tests odoo from 8.0 to 17.0
* [IMP] arcangelo improvements: test odoo from 8.0 to 17.0
* [IMP] arcangelo switch -lll
* [IMP] arcaneglo: rules reorganization
* [IMP] arcangelo: trigger management and new param ctx
* [IMP] arcangelo: new switch -R to select rules to apply

2.0.14 (2024-02-07)
~~~~~~~~~~~~~~~~~~~

* [FIX] Quality rating formula
* [FIX] please install python --python=3.7
* [IMP] please publish marketplace
* [IMP] read-only repository
* [IMP] arcangelo improvements
* [IMP] gen_readme.py manifest rewrite improvements
* [IMP] cvt_csv_coa.py improvements
* [IMP] please test with new switch -D
* [IMP] run_odoo_debug improvements



Credits
=======

Copyright
---------

SHS-AV s.r.l. <https://www.shs-av.com/>


Authors
-------

* `Zeroincombenze srls <https://www.zeroincombenze.it>`__



Contributors
------------

* `Antonio M. Vigliotti <antoniomaria.vigliotti@gmail.com>`__


|
|

.. |Maturity| image:: https://img.shields.io/badge/maturity-Beta-yellow.png
    :target: https://odoo-community.org/page/development-status
    :alt: 
.. |license gpl| image:: https://img.shields.io/badge/licence-AGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/agpl-3.0-standalone.html
    :alt: License: AGPL-3
.. |license opl| image:: https://img.shields.io/badge/licence-OPL-7379c3.svg
    :target: https://www.odoo.com/documentation/user/9.0/legal/licenses/licenses.html
    :alt: License: OPL
.. |Tech Doc| image:: https://www.zeroincombenze.it/wp-content/uploads/ci-ct/prd/button-docs-2.svg
    :target: https://wiki.zeroincombenze.org/en/Odoo/2.1.3/dev
    :alt: Technical Documentation
.. |Help| image:: https://www.zeroincombenze.it/wp-content/uploads/ci-ct/prd/button-help-2.svg
    :target: https://wiki.zeroincombenze.org/it/Odoo/2.1.3/man
    :alt: Technical Documentation
.. |Try Me| image:: https://www.zeroincombenze.it/wp-content/uploads/ci-ct/prd/button-try-it-2.svg
    :target: https://erp2.zeroincombenze.it
    :alt: Try Me
.. |Zeroincombenze| image:: https://avatars0.githubusercontent.com/u/6972555?s=460&v=4
   :target: https://www.zeroincombenze.it/
   :alt: Zeroincombenze
.. |en| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/flags/en_US.png
   :target: https://www.facebook.com/Zeroincombenze-Software-gestionale-online-249494305219415/
.. |it| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/flags/it_IT.png
   :target: https://www.facebook.com/Zeroincombenze-Software-gestionale-online-249494305219415/
.. |check| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/check.png
.. |no_check| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/no_check.png
.. |menu| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/menu.png
.. |right_do| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/right_do.png
.. |exclamation| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/exclamation.png
.. |warning| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/warning.png
.. |same| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/same.png
.. |late| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/late.png
.. |halt| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/halt.png
.. |info| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/awesome/info.png
.. |xml_schema| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/certificates/iso/icons/xml-schema.png
   :target: https://github.com/zeroincombenze/grymb/blob/master/certificates/iso/scope/xml-schema.md
.. |DesktopTelematico| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/certificates/ade/icons/DesktopTelematico.png
   :target: https://github.com/zeroincombenze/grymb/blob/master/certificates/ade/scope/Desktoptelematico.md
.. |FatturaPA| image:: https://raw.githubusercontent.com/zeroincombenze/grymb/master/certificates/ade/icons/fatturapa.png
   :target: https://github.com/zeroincombenze/grymb/blob/master/certificates/ade/scope/fatturapa.md
.. |chat_with_us| image:: https://www.shs-av.com/wp-content/chat_with_us.gif
   :target: https://t.me/Assitenza_clienti_powERP
