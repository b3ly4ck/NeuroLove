import pandas as pd
import numpy as np
import random
import scipy.sparse as sp
from implicit.evaluation import mean_average_precision_at_k, train_test_split
from implicit.approximate_als import FaissAlternatingLeastSquares
from implicit.nearest_neighbours import CosineRecommender, BM25Recommender, TFIDFRecommender
from implicit.cpu.lmf import LogisticMatrixFactorization
from implicit.bpr import BayesianPersonalizedRanking
from implicit.als import AlternatingLeastSquares
from lightfm import LightFM

# Read data from CSV
train_df = pd.read_csv('train.csv', parse_dates=['timestamp'])

# Function to split data chronologically
def chrono_split(df: pd.DataFrame, split_by_column: str = 'user_id', ratio: float = 0.7, col_timestamp: str = 'timestamp'):
    df = df.sort_values([split_by_column, col_timestamp])  # Sort by user and timestamp
    groups = df.groupby(split_by_column)  # Group by user
    df["count"] = groups[split_by_column].transform("count")  # Count items per user
    df["rank_s"] = groups.cumcount() + 1  # Create ranking per user
    ratio = [ratio, 1 - ratio]  # Define ratio for splitting
    splits = []
    prev_threshold = None
    for threshold in np.cumsum(ratio):  # Split data based on ratio
        condition = df["rank_s"] <= round(threshold * df["count"])  # Apply condition for split
        if prev_threshold is not None:
            condition &= df["rank_s"] > round(prev_threshold * df["count"])  # Adjust for previous threshold
        splits.append(df[condition].drop(["rank_s", "count"], axis=1))  # Store the split data
        prev_threshold = threshold
    return splits

# Function to split data into training and validation sets
def train_val_split(train_df: pd.DataFrame, val_users_n: int = 200_000):
    user_ids = train_df['user_id'].unique()  # Get unique user IDs
    user_ids_val = random.sample(list(user_ids), val_users_n)  # Randomly sample validation users
    condition = train_df['user_id'].isin(user_ids_val)  # Get the validation data
    val = train_df[condition]
    val_no_targets, val_targets = chrono_split(val, ratio=0.7)  # Chronological split for validation
    train = pd.concat([train_df[~condition], val_no_targets]).sort_values('timestamp')  # Train data
    return train, val_no_targets, val_targets

# Split the data
train, val_no_targets, val_targets = train_val_split(train_df, val_users_n=100_000)

# Function to compute APK (Average Precision at K)
def apk(actual, predicted, k=10):
    if len(predicted) > k:
        predicted = predicted[:k]
    score = 0.0
    num_hits = 0.0
    for i, p in enumerate(predicted):
        if p in actual and p not in predicted[:i]:
            num_hits += 1.0
        score += num_hits / (i + 1.0)
    if not actual:
        return 0.0
    return score / min(len(actual), k)

# Function to compute MAP@K (Mean Average Precision at K)
def mapk(actual, predicted, k=10):
    return np.mean([apk(a, p, k) for a, p in zip(actual, predicted)])

# Prepare the validation labels
val_labels = val_targets.groupby('user_id')['video_id'].apply(lambda x: x.tolist()).tolist()

# Get the most popular video IDs for training
train_best_cols = train['video_id'].value_counts().index[:10]

# Compute MAP@K for validation
mapk(val_labels, [train_best_cols] * len(val_labels), k=10)

# Compute video features based on 'like' interactions
train['is_like'] = train['interaction_type'].apply(lambda x: 1 if x == 'like' else 0)
video_features = train.groupby('video_id')['is_like'].agg(['sum', 'count'])
video_features['index'] = video_features['sum'] * 10 + video_features['count']
video_features['video_id'] = video_features.index

# Sort video features and compute MAP@K for best videos
train_best_cols = video_features.sort_values(by='index')[::-1][:10].index.tolist()
mapk(val_labels, [train_best_cols] * len(val_labels), k=10)

# Add 'index' to train dataset
video_features[['video_id', 'index']].index = range(video_features.shape[0])
video_features['range'] = range(video_features.shape[0])
video_features = video_features.set_index('range')
train = train.merge(video_features[['video_id', 'index']], on='video_id')

# Normalize 'index' by raising to the power of 0.25
train['index'] = train['index'].map(lambda x: x ** 0.25)

# Mapping for users and items
users_inv_mapping = dict(enumerate(train_df['user_id'].unique()))
users_mapping = {v: k for k, v in users_inv_mapping.items()}
items_inv_mapping = dict(enumerate(train_df['video_id'].unique()))
items_mapping = {v: k for k, v in items_inv_mapping.items()}

# Get COO matrix for training data
def get_coo_matrix(df, user_col='user_id', item_col='item_id', weight_col=None, users_mapping=None, items_mapping=None):
    if weight_col is None:
        weights = np.ones(len(df), dtype=np.float32)
    else:
        weights = df[weight_col].astype(np.float32)
    interaction_matrix = sp.coo_matrix((weights, (df[user_col].map(users_mapping.get), df[item_col].map(items_mapping.get))))
    return interaction_matrix

# Prepare the train matrix
train_mat = get_coo_matrix(df=train, user_col='user_id', item_col='video_id', weight_col='index', users_mapping=users_mapping, items_mapping=items_mapping).tocsr()

# Train the LightFM model
model = LightFM(no_components=5)
model.fit(train_mat)

# Prediction function
def predict_impl(model, test_users, mat, users_mapping, items_inv_mapping, N=10):
    recs, scores = [], []
    for id in test_users:
        row_id = users_mapping[id]
        ranks = model.predict(row_id, mat[row_id])
        recs += [[items_inv_mapping.get(it) for it in ranks[0]]]
        scores += [ranks[1]]
    return recs, scores

# Batched prediction function
def predict_impl_batched(model, test_users, mat, users_mapping, items_inv_mapping, batch_size=1024, N=10):
    recs, scores = [], []
    N = len(test_users)
    for i in range(0, N, batch_size):
        ids = test_users[i:i+batch_size]
        row_id = [users_mapping[id] for id in ids]
        ranks_lst = model.predict(row_id, mat[row_id], N=N)
        for ranks in ranks_lst:
            recs += [[items_inv_mapping.get(it) for it in ranks[0]]]
            scores += [ranks[1]]
    return recs, scores

# Prepare the validation group
val_group = val_targets.groupby('user_id')
act = val_group['video_id'].agg(lambda x: x.tolist()).tolist()
val_users = val_group.agg(lambda x: x.tolist()).index.tolist()

# Set the top-K value
ktop = 100

# Predict and compute MAP@K for validation set
test_preds, test_scores = predict_impl(model, val_users, train_mat, users_mapping, items_inv_mapping, N=ktop)
mapk(val_labels, test_preds, k=ktop)

# Save predictions to parquet
pd.DataFrame({'preds': test_preds, 'scores': test_scores}).to_parquet('TFIDF_preds_val100.parquet')

# Final processing for the train dataset and model
train_df['is_like'] = train_df['interaction_type'].apply(lambda x: 1 if x == 'like' else 0)
video_features = train_df.groupby('video_id')['is_like'].agg(['sum', 'count'])
video_features['index'] = video_features['sum'] * 10 + video_features['count']
video_features['video_id'] = video_features.index
video_features[['video_id', 'index']].index = range(video_features.shape[0])
video_features['range'] = range(video_features.shape[0])
video_features = video_features.set_index('range')
train_df = train_df.merge(video_features[['video_id', 'index']], on='video_id')
train_df['index'] = train_df['index'].map(lambda x: x ** 0.25)

# Prepare the train matrix and model
train_mat = get_coo_matrix(df=train_df, user_col='user_id', item_col='video_id', weight_col='index', users_mapping=users_mapping, items_mapping=items_mapping).tocsr()
model = TFIDFRecommender(K=ktop)
model.fit(train_mat)

# Predict on the test set and save predictions
sample_sub = pd.read_csv('sample_submission.csv')
test_id = sample_sub['user_id'].tolist()
test_preds, test_scores = predict_impl(model, test_id, train_mat, users_mapping, items_inv_mapping, N=ktop)
pd.DataFrame({'preds': test_preds, 'scores': test_scores}).to_parquet('TFIDF_preds_test100.parquet')
