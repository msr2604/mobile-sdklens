# 🎓 For researchers

**For you if:** you want to scan many apps, reuse the data, or repeat our numbers.

## Scan many apps

```sh
sdklens batch apps/ --out results/ --jobs 2
```

Each app runs in its own process with a time limit. Stopped halfway? Run it again with
`--resume`. Details: [batch](batch.md).

## Make your results repeatable 🔁

Put three values from `results/batch.json` in your paper: `sdklens_version`,
`registry_version` and `registry_content_hash`. Anyone with the same three can rerun your scan.

In your own code, read `schema_version` in each JSON first
([output guide](output-schema.md)).

## Know the limits

- It reports only the SDKs in its registry (254 today).
- It reads files. It never runs an app, so it cannot see what data is sent.
- Shrunk Android apps hide some SDKs: 51 of 54 were found in our test apps.
- iOS App Store apps are encrypted, so far fewer SDKs are found there. Do not compare the two
  stores head to head.
- A status counts SDKs that are only "possible" too. Use `listed_possible` and `set_up_only`
  to keep weak evidence apart.
- Accuracy on real store apps is not measured yet, and ownership facts have had no careful
  second review.

Numbers and method: [Accuracy](accuracy.md). To rebuild the test apps:
the [benchmark repository](https://github.com/msr2604/mobile-sdklens-bench) (mobile-sdklens-bench).

## Licence and citing 📄

- **Code:** Apache-2.0.
- **Registry data:** CC-BY-4.0. Use it, share it, and credit "the sdklens registry" with the
  registry version.
- **Cite:** use GitHub's "Cite this repository" button.

## Ground rules 🤝

- Scan only apps you have the right to analyse.
- Found something about someone else's app? Tell its makers first, in private, and give them
  time to answer before you publish.
- Never upload other people's apps to this project.
