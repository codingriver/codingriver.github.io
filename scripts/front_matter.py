"""Load front matter without rejecting articles that have invalid dates."""

import yaml


class FrontMatterLoader(yaml.SafeLoader):
    pass


def load_timestamp(loader, node):
    try:
        return loader.construct_yaml_timestamp(node)
    except ValueError:
        # Preserve the original scalar so each consumer can handle an invalid date.
        return loader.construct_scalar(node)


FrontMatterLoader.add_constructor('tag:yaml.org,2002:timestamp', load_timestamp)


def load_front_matter(text):
    return yaml.load(text, Loader=FrontMatterLoader) if text.strip() else {}
