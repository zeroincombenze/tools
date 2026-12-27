#!/home/odoo/devel/venv/bin/python3.8
# -*- coding: utf-8 -*-
# Copyright (C) 2015-2025 SHS-AV s.r.l. (<http://www.zeroincombenze.org>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""
Zeroincombenze® unit test library for python programs Regression Test Suite
"""
from __future__ import print_function, unicode_literals
import os
import re
import shutil
import sys
import tempfile

from z0lib import z0lib
from zerobug import z0test


__version__ = "2.1.4"

MODULE_ID = "wok_code"
TEST_FAILED = 1
TEST_SUCCESS = 0


def version():
    return __version__


class RegressionTest:

    def setup(self):
        # super(, self).setup()
        if os.path.basename(os.getcwd()) == "tests":
            self.testdir = os.getcwd()
            self.rundir = os.path.dirname(os.getcwd())
        else:
            self.testdir = os.path.join(os.getcwd(), "tests")
            self.rundir = os.getcwd()
        self.odoo_testdir = os.path.join(self.testdir, "res")
        # Repositories left by an interrupted test make clone fail
        self.remove_test_repos()
        if not os.path.isdir(self.odoo_testdir):
            os.mkdir(self.odoo_testdir)
        z0lib.os_system(
            "build_cmd %s" % os.path.join(self.rundir, "scripts", "deploy_odoo.py")
        )

    def teardown(self):
        self.remove_test_repos()

    def remove_test_repos(self):
        for name in ("oca16", "16.0", "17.0", "extra18"):
            path = os.path.join(self.odoo_testdir, name)
            if os.path.isdir(path):
                shutil.rmtree(path)

    def find_cmd_in_stdout(self, cmd, stdout):
        self.assertTrue(
            re.search(".*" + cmd, stdout, re.MULTILINE | re.DOTALL),
            msg="Cmd <<<%s>>> not found!" % cmd,
        )

    def _test_01_version(self):
        sts, stdout, stderr = z0lib.os_system_traced(
            "deploy_odoo --version", rtime=False
        )
        self.assertEqual(sts, 0, msg_info="deploy_odoo --version")
        self.assertEqual(__version__, (stdout + stderr).split("\n")[0])

    def test_02_clone_oca(self):
        # Create repository oca16
        git_dir = os.path.join(self.odoo_testdir, "oca16")
        cmd = "deploy_odoo clone -mTv -b16.0 -Goca -p %s -r %s" % (
            git_dir,
            "OCB,crm,l10n-italy,web",
        )
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            "git clone https://github.com/odoo/odoo.git .* -b 16.0"
            " --depth=1 --single-branch",
            stdout,
        )
        self.find_cmd_in_stdout(
            "git clone https://github.com/OCA/crm.git .* -b 16.0"
            " --depth=1 --single-branch",
            stdout,
        )
        self.find_cmd_in_stdout(
            "git clone https://github.com/OCA/l10n-italy.git .* -b 16.0"
            " --depth=1 --single-branch",
            stdout,
        )
        self.find_cmd_in_stdout(
            "git clone https://github.com/OCA/web.git .* -b 16.0"
            " --depth=1 --single-branch",
            stdout,
        )
        self.find_cmd_in_stdout("odoo +16.0 +odoo", stdout)
        self.find_cmd_in_stdout("crm +16.0 +oca", stdout)
        self.find_cmd_in_stdout("l10n-italy +16.0 +oca", stdout)
        self.find_cmd_in_stdout("web +16.0 +oca", stdout)

    def test_03_clone_zero(self):
        # create repo 16.0 (zero) w/o l10n-italy
        git_dir = os.path.join(self.odoo_testdir, "16.0")
        cmd = "deploy_odoo clone -KmTv -b16.0 -gzero -Gzero -p %s -r %s" % (
            git_dir,
            "OCB,crm,web",
        )
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            "git clone git@github.com:zeroincombenze/OCB.git .* -b 16.0", stdout
        )
        self.find_cmd_in_stdout(
            "git clone git@github.com:zeroincombenze/crm.git .* -b 16.0", stdout
        )
        self.find_cmd_in_stdout(
            "git clone git@github.com:zeroincombenze/web.git .* -b 16.0", stdout
        )
        self.find_cmd_in_stdout("OCB +16.0 +zero", stdout)
        self.find_cmd_in_stdout("crm +16.0 +zero", stdout)
        self.find_cmd_in_stdout("web +16.0 +zero", stdout)

    def test_04_amend(self):
        git_dir = os.path.join(self.odoo_testdir, "16.0")
        cmd = (
            "deploy_odoo amend -KmTv -b16.0 -gzero -Gzero -p %s"
            " -r OCB,crm,l10n-italy,web" % git_dir
        )
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            "git clone git@github.com:zeroincombenze/l10n-italy.git .* -b 16.0", stdout
        )
        self.find_cmd_in_stdout("l10n-italy +16.0 +zero", stdout)

    def test_05_update(self):
        git_dir = os.path.join(self.odoo_testdir, "16.0")
        cmd = "deploy_odoo update -Tv -b16.0 -gzero -Gzero -p %s" % git_dir
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            " cd %s.*git pull --ff-only origin 16.0" % git_dir, stdout
        )

    def test_06_checkout(self):
        git_dir = os.path.join(self.odoo_testdir, "oca16")
        new_dir = os.path.join(self.odoo_testdir, "17.0")
        cmd = "deploy_odoo new-branch -mTv -b%s -gzero -Gzero -p %s -o %s" % (
            "17.0",
            new_dir,
            git_dir,
        )
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            "git clone git@github.com:zeroincombenze/OCB.git", stdout
        )
        self.find_cmd_in_stdout("please defcon gitignore", stdout)
        self.find_cmd_in_stdout("please defcon precommit", stdout)
        self.find_cmd_in_stdout("git remote add upstream", stdout)
        self.find_cmd_in_stdout("git checkout -b 17.0", stdout)
        self.find_cmd_in_stdout("rsync -avz --delete --exclude.*", stdout)
        self.find_cmd_in_stdout("cp .*/odoo-bin", stdout)
        self.find_cmd_in_stdout("OCB +17.0 +zero", stdout)
        self.find_cmd_in_stdout("crm +17.0 +zero", stdout)
        self.find_cmd_in_stdout("l10n-italy +17.0 +zero", stdout)
        self.find_cmd_in_stdout("web +17.0 +zero", stdout)

    def test_09_clone_extra(self):
        git_dir = os.path.join(self.odoo_testdir, "extra18")
        cmd = "deploy_odoo clone -mTv -b18.0 -Goca -x %s -p %s"
        sts, stdout, stderr = z0lib.os_system_traced(
            cmd % ("credit,enterprise", git_dir), rtime=False
        )
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            "git clone git@github.com:odoo/enterprise.git enterprise/ -b 18.0"
            " --depth=1 --single-branch",
            stdout,
        )
        self.find_cmd_in_stdout("OCA/credit-control.git credit-control/", stdout)
        self.find_cmd_in_stdout("enterprise +18.0 +odoo", stdout)
        self.assertFalse("website" in stdout, msg_info="website not required")

        # Private repositories must be explicitly required
        shutil.rmtree(git_dir)
        sts, stdout, stderr = z0lib.os_system_traced(
            cmd % ("all", git_dir), rtime=False
        )
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout("OCA/website.git website/", stdout)
        self.assertFalse("enterprise.git" in stdout, msg_info="enterprise in all")

    def test_10_what(self):
        cmd = "deploy_odoo what -b18.0 -Goca"
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout(
            "\nodoo +default +18.0 +odoo +https://github.com/odoo/odoo.git", stdout
        )
        self.find_cmd_in_stdout("\nweb +default +18.0 +oca +[^ ]+OCA/web.git", stdout)
        self.assertFalse("credit-control" in stdout, msg_info="extra not required")
        self.find_cmd_in_stdout("\nmanagement-system +default", stdout)
        self.assertFalse("mgmtsystem" in stdout, msg_info="old name of repository")

        cmd = "deploy_odoo what -b18.0 -Goca -x credit,enterprise"
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout("\nweb +default +18.0 +oca", stdout)
        self.find_cmd_in_stdout("\ncredit-control +credit +18.0 +oca", stdout)
        self.find_cmd_in_stdout(
            "\nenterprise +enterprise +18.0 +odoo +git@github.com:odoo/enterprise.git",
            stdout,
        )
        self.assertFalse("website" in stdout, msg_info="website not required")

        # Default branch
        cmd = "deploy_odoo what -Goca"
        sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
        self.assertEqual(sts, 0, msg_info=cmd)
        self.find_cmd_in_stdout("Missing Odoo branch: 20.0 will be used", stdout)
        self.find_cmd_in_stdout("\nweb +default +20.0 +oca", stdout)

    # Tests on real git repositories, w/o network: origins are local directories

    def git(self, path, args):
        sts, stdout, stderr = z0lib.os_system_traced(
            "git -C %s %s" % (path, args), rtime=False
        )
        if sts != 0:
            raise RuntimeError("git %s (%s): %s" % (args, path, stderr))
        return stdout.strip()

    def write_n_commit(self, path, fn, content, push=None):
        with open(os.path.join(path, fn), "w") as fd:
            fd.write(content)
        self.git(path, "add .")
        self.git(path, "commit -q -m %s" % content)
        if push:
            self.git(path, "push -q origin HEAD:%s" % push)

    def read_file(self, path, fn):
        with open(os.path.join(path, fn), "r") as fd:
            return fd.read()

    def build_git_env(self, root, repos):
        """Create an Odoo 12.0 root where origin of every repo is 1 commit ahead"""
        for name in ("AUTHOR", "COMMITTER"):
            os.environ["GIT_%s_NAME" % name] = "test"
            os.environ["GIT_%s_EMAIL" % name] = "test@example.com"
        odoo_root = os.path.join(root, "12.0")
        remote = os.path.join(root, "zeroincombenze")
        for path in (remote, os.path.join(root, "work")):
            os.makedirs(path)
        for repo in ["OCB"] + repos:
            bare = os.path.join(remote, repo + ".git")
            work = os.path.join(root, "work", repo)
            self.git(root, "init -q --bare -b 12.0 %s" % bare)
            self.git(root, "init -q -b 12.0 %s" % work)
            self.git(work, "remote add origin %s" % bare)
            if repo == "OCB":
                for name in ("addons", "odoo"):
                    os.mkdir(os.path.join(work, name))
                    open(os.path.join(work, name, "__init__.py"), "w").close()
                open(os.path.join(work, "odoo-bin"), "w").close()
                with open(os.path.join(work, ".gitignore"), "w") as fd:
                    fd.write("".join("/%s\n" % x for x in repos))
            self.write_n_commit(work, "file.txt", "first", push="12.0")
            tgtdir = odoo_root if repo == "OCB" else os.path.join(odoo_root, repo)
            self.git(root, "clone -q --single-branch -b 12.0 %s %s" % (bare, tgtdir))
            self.write_n_commit(work, "file.txt", "second", push="12.0")
        return odoo_root

    def run_update(self, odoo_root, opts=""):
        # Test the source code, not the installed package
        cmd = "%s %s update -v -p %s %s" % (
            sys.executable,
            os.path.join(self.rundir, "scripts", "deploy_odoo.py"),
            odoo_root,
            opts,
        )
        return z0lib.os_system_traced(cmd, rtime=False)

    def test_07_update_git(self):
        root = os.path.realpath(tempfile.mkdtemp())
        try:
            odoo_root = self.build_git_env(
                root, ["clean", "conflict", "dirty", "diverged", "oldstash"]
            )
            path = dict(
                (x, os.path.join(odoo_root, x))
                for x in ("clean", "conflict", "dirty", "diverged", "oldstash")
            )
            for repo in ("conflict", "oldstash"):
                with open(os.path.join(path[repo], "file.txt"), "w") as fd:
                    fd.write("mine")
            self.git(path["oldstash"], "stash")
            with open(os.path.join(path["dirty"], "new.txt"), "w") as fd:
                fd.write("mine")
            self.git(path["dirty"], "add new.txt")
            self.write_n_commit(path["diverged"], "local.txt", "local")

            sts, stdout, stderr = self.run_update(odoo_root)
            self.assertEqual(sts, 1, msg_info="update with errors must fail")
            for repo in ("clean", "conflict", "dirty", "oldstash"):
                self.assertEqual(
                    self.read_file(path[repo], "file.txt"),
                    "second",
                    msg_info="%s pulled" % repo,
                )
            # Table must show the repository after pull
            self.find_cmd_in_stdout("\nclean +12.0 [^\n]+ second", stdout)
            # Failure must be shown, local commit must be kept
            self.assertEqual(self.git(path["diverged"], "log -1 --format=%s"), "local")
            self.find_cmd_in_stdout("2 repositories with errors", stdout)
            self.find_cmd_in_stdout("diverged: git pull failed", stdout)
            self.find_cmd_in_stdout("conflict: updated, but local changes", stdout)
            # Local changes must be restored or kept in stash
            self.assertEqual(self.read_file(path["dirty"], "new.txt"), "mine")
            self.assertEqual(self.git(path["dirty"], "stash list"), "")
            self.assertEqual(self.git(path["conflict"], "status --porcelain"), "")
            self.assertEqual(
                self.git(path["conflict"], "show stash@{0}:file.txt"), "mine"
            )
            # Stash of the user must be untouched
            self.assertEqual(
                self.git(path["oldstash"], "show stash@{0}:file.txt"), "mine"
            )
        finally:
            shutil.rmtree(root)

    def test_08_update_git_branch(self):
        root = os.path.realpath(tempfile.mkdtemp())
        try:
            odoo_root = self.build_git_env(root, ["dirty", "missing", "web"])
            for repo in ("OCB", "dirty", "web"):
                work = os.path.join(root, "work", repo)
                self.git(work, "checkout -q -b 14.0")
                self.write_n_commit(work, "file14.txt", "v14", push="14.0")
            dirty = os.path.join(odoo_root, "dirty")
            with open(os.path.join(dirty, "file.txt"), "w") as fd:
                fd.write("mine")

            sts, stdout, stderr = self.run_update(odoo_root, opts="-b 14.0")
            self.assertEqual(sts, 1, msg_info="update with missing branch must fail")
            self.find_cmd_in_stdout("missing: cannot checkout 14.0", stdout)
            self.find_cmd_in_stdout("\nweb +14.0 [^\n]+ v14", stdout)
            for repo, branch in (("", "14.0"), ("web", "14.0"), ("missing", "12.0")):
                path = os.path.join(odoo_root, repo)
                self.assertEqual(
                    self.git(path, "rev-parse --abbrev-ref HEAD"),
                    branch,
                    msg_info="branch of %s" % (repo or "OCB"),
                )
            # Branch 12.0 must not receive the commits of 14.0
            self.assertEqual(
                self.git(os.path.join(odoo_root, "web"), "log -1 --format=%s 12.0"),
                "first",
            )
            # Changes made on 12.0 must not be applied on 14.0
            self.assertEqual(self.read_file(dirty, "file.txt"), "second")
            self.assertEqual(self.git(dirty, "show stash@{0}:file.txt"), "mine")
            self.find_cmd_in_stdout("dirty: changes made on branch 12.0", stdout)
        finally:
            shutil.rmtree(root)

    def test_11_update_addons_conf(self):
        root = os.path.realpath(tempfile.mkdtemp())
        ee_repos = ["enterprise", "oca-pr", "ridix", "ridix-common"]
        try:
            odoo_root = self.build_git_env(root, ee_repos + ["account", "web"])
            for name, is_ee in (("odoo12.conf", False), ("odoo12-ee.conf", True)):
                config = os.path.join(root, name)
                with open(config, "w") as fd:
                    fd.write("[options]\naddons_path = /tmp\n")
                cmd = "%s %s status -A -p %s -c %s" % (
                    sys.executable,
                    os.path.join(self.rundir, "scripts", "deploy_odoo.py"),
                    odoo_root,
                    config,
                )
                sts, stdout, stderr = z0lib.os_system_traced(cmd, rtime=False)
                self.assertEqual(sts, 0, msg_info=cmd)
                content = self.read_file(root, name)
                paths = re.search("addons_path *= *(.*)", content).group(1).split(",")
                self.assertTrue(os.path.join(odoo_root, "web") in paths)
                for repo in ee_repos:
                    self.assertEqual(
                        os.path.join(odoo_root, repo) in paths,
                        is_ee,
                        msg_info="%s in %s" % (repo, name),
                    )
                # Odoo, then oca-pr, then the other repositories
                repos = [
                    os.path.basename(x)
                    for x in paths
                    if os.path.dirname(x) == odoo_root and not x.endswith("/addons")
                ]
                self.assertEqual(
                    repos,
                    (
                        ["oca-pr", "account", "enterprise"]
                        + ["ridix", "ridix-common", "web"]
                        if is_ee
                        else ["account", "web"]
                    ),
                    msg_info="order in %s" % name,
                )
                self.assertTrue(
                    paths.index(os.path.join(odoo_root, "addons"))
                    < paths.index(os.path.join(odoo_root, repos[0]))
                )
        finally:
            shutil.rmtree(root)


#
# Run main if executed as a script
if __name__ == "__main__":
    exit(
        z0test.main_local(
            z0test.parseoptest(sys.argv[1:], version=version()), RegressionTest
        )
    )
