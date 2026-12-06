# 📝 Corrections

The sdklens registry states facts about companies: who publishes an SDK, its parent
companies, and the countries named for them. Each fact links to its source. If you think a fact
is wrong, out of date, or unfairly worded, please tell us. Vendors are welcome to do so.

## How to ask

Choose either channel:

- **Public:** open a [registry correction](https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml)
  issue.
- **Private:** open a [private report](https://github.com/msr2604/mobile-sdklens/security/advisories/new) on GitHub and start the title with
  "Correction:". Only you and the maintainers can see it. Use this if you prefer the request
  not to be public, or if you represent the company concerned.

Please include:

1. the SDK and the fact (the `src/sdklens/registry/data/sdks/<id>.toml` file, or the line from a report);
2. what you believe is wrong;
3. a primary source that supports the correction (an official filing, a registry such as
   GLEIF, a government publication, or the company's own published terms or policy).

You do not need to be a lawyer or use legal language.

## What happens next

```mermaid
flowchart LR
    A["✉️ You ask<br/>(public issue or private report)"] --> B["👀 We acknowledge<br/>within 5 business days"]
    B --> C["🔗 We check the sources"]
    C -->|supported| D["✏️ Fact changed or removed<br/>+ changelog entry"]
    C -->|not supported| E["💬 We explain why,<br/>with sources"]
    D & E --> F["Reply within 30 days"]
```

| Step | Goal |
|---|---|
| We acknowledge your request | within 5 business days |
| We reply with the sources we checked and our decision | within 30 days |

If the sources support the correction, we change or remove the fact in the repository and
record the change in the [changelog](CHANGELOG.md). The change reaches people who installed
sdklens with the next release; reports made with an older release keep the old fact, and
every report states the registry version it used. If the sources do not support the
correction, we explain why, with sources. You can reply with more information at any time.

These are goals, not guarantees: sdklens has one volunteer maintainer. We will tell you if a
request will take longer.

The registry's facts were gathered from the sources they cite and have not yet been checked
by a second person (see "Review" in the [registry guide](registry/README.md)), so mistakes
are possible. We would rather hear about one than leave it in.

## What we will not do

- Replace a sourced fact with an unsourced statement.
- Add labels or opinions about a company, in either direction.
- Publish the contents of a private request without your permission. A public fact change
  links only to the public sources it relies on.
