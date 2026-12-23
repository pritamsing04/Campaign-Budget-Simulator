CREATE TABLE customers (
    customer_key VARCHAR PRIMARY KEY,
    source_row BIGINT UNIQUE NOT NULL,
    arm VARCHAR NOT NULL CHECK (arm IN ('mens_email', 'womens_email', 'control')),
    recency TINYINT NOT NULL,
    history_segment VARCHAR NOT NULL,
    history DOUBLE NOT NULL,
    mens TINYINT NOT NULL,
    womens TINYINT NOT NULL,
    zip_code VARCHAR NOT NULL,
    newbie TINYINT NOT NULL,
    channel VARCHAR NOT NULL,
    conversion TINYINT NOT NULL,
    visit TINYINT NOT NULL,
    post_campaign_spend DOUBLE NOT NULL
);

CREATE TABLE customer_splits (
    customer_key VARCHAR PRIMARY KEY REFERENCES customers (customer_key),
    arm VARCHAR NOT NULL CHECK (arm IN ('mens_email', 'womens_email', 'control')),
    split VARCHAR NOT NULL CHECK (split IN ('development', 'holdout'))
);
