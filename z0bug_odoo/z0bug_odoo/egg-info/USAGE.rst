Usage Details
-------------

.. $include testenv_usage.rst

Model data declaration
~~~~~~~~~~~~~~~~~~~~~~

.. $include testenv_usage_model_data_declaration.rst

Magic relationship
~~~~~~~~~~~~~~~~~~

.. $include testenv_usage_magic_relationship.rst

External reference
~~~~~~~~~~~~~~~~~~

.. $include testenv_usage_external_reference.rst

Module test execution session
-----------------------------

Introduction
~~~~~~~~~~~~

.. $include testenv_usage_execution_session.rst

Data values
-----------

.. $include testenv_usage_data_values.rst

company_id
~~~~~~~~~~

.. $include testenv_usage_data_company_id.rst

boolean
~~~~~~~

.. $include testenv_usage_data_boolean.rst

char / text
~~~~~~~~~~~

.. $include testenv_usage_data_char.rst

integer / float / monetary
~~~~~~~~~~~~~~~~~~~~~~~~~~

.. $include testenv_usage_data_numeric.rst

date / datetime
~~~~~~~~~~~~~~~

.. $include testenv_usage_data_datetime.rst

many2one
~~~~~~~~

.. $include testenv_usage_data_many2one.rst

one2many / many2many
~~~~~~~~~~~~~~~~~~~~

.. $include testenv_usage_data_2many.rst

binary
~~~~~~

.. $include testenv_usage_data_binary.rst

Useful External Reference
-------------------------

.. $include testenv_useful_external_reference.csv

Functions
---------

.. $include testenv_usage_functions.rst

Rename modules keeping their data
---------------------------------

**z0bug-module-rename** renames installed Odoo modules (Odoo 10.0 to 20.0) directly
in the database, keeping all their data: module record, XML-IDs, dependencies
and view keys. Use it when a module must change name, e.g. to avoid a conflict
with an OCA module name. Odoo must be stopped.

Declare the couples in the Odoo configuration file:

::

    [steady_migration]
    module_rename = [(old1,new1),(old2,new2)]

A couple is skipped when the new module is already installed, the old module is
not in the database or the new module is not found in addons_path.

::

    z0bug-module-rename -c /etc/odoo/odoo.conf -d DB -n    # dry run
    z0bug-module-rename -c /etc/odoo/odoo.conf -d DB
    odoo -c /etc/odoo/odoo.conf -d DB -u new1,new2 --stop-after-init

When the package is not installed in the Odoo venv of the database, run the
script file with that venv's Python
(``<venv>/bin/python <path>/z0bug_odoo/scripts/module_rename.py``).
