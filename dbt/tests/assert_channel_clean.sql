-- cleaning worked: no lowercase or blank channel names left
select channel_name from {{ ref('dim_channel') }}
where channel_name <> upper(channel_name) or trim(channel_name) = ''
