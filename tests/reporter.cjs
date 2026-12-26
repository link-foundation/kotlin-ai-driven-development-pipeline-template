// Resolve dependencies from the generated Kotlin workspace.
const assert = require('node:assert/strict');
const load = require('node:module').createRequire(process.cwd() + '/package.json');
const workspace = load('./packages/kotlin-pipeline-example-test/package.json');
assert.equal(workspace.devDependencies['kotlin-web-helpers'], '3.5.4');
assert.equal(load('./node_modules/kotlin-web-helpers/package.json').version, '3.5.4');
const Mocha = load('mocha');
const mocha = new Mocha({ reporter: load('kotlin-web-helpers/dist/mocha-kotlin-reporter.js') });
mocha.suite.addTest(new Mocha.Test('reporter smoke', () => {}));
mocha.run(failures => { process.exitCode = failures; });
