import os
import pandas as pd
import plotly.express as px
import yaml
from flask import Flask, render_template

app = Flask(__name__)

@app.route('/')
def sprit_chart():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    file_path = os.path.join(script_dir, 'sprit.yml')

    with open(file_path, 'r', encoding='utf-8') as file:
        data = yaml.safe_load(file)

    # Behandl data
    sprit_list = []
    for sprit_id, sprit_data in data['sprit']['id'].items():
        beholdning_value = sprit_data['beholdning']
        if isinstance(beholdning_value, str) and '%' in beholdning_value:
            # 🔥 FIX: Konverter % til HELTAL (40% → 40, ikke 0.4)
            beholdning_value = float(beholdning_value.replace('%', '').strip())
        else:
            beholdning_value = float(beholdning_value)

        sprit_list.append({
            'id': int(sprit_id),
            'hospital': sprit_data['hospital'],
            'lokale': f"Lokale {sprit_data['lokale']}",  # 🔥 FIX: Konverter lokale til string
            'beholdning': int(beholdning_value)  # 🔥 FIX: Brug heltal (40, 60, 100)
        })

    df = pd.DataFrame(sprit_list)

    # Opret et læsevenligt label, fx 'Riget - Lokale 1'
    df['sted'] = df['hospital'] + " - " + df['lokale']

    # Sorter så de laveste beholdninger vises øverst (eller efter hospital)
    df = df.sort_values(by='beholdning', ascending=True)

    # Opret vandret bar-chart
    fig = px.bar(
        df,
        x='beholdning',
        y='sted',
        orientation='h',
        color='beholdning',
        color_continuous_scale=[
            [0.0, '#e74c3c'],   # Rød (lav/tom)
            [0.4, '#f39c12'],   # Orange/gul
            [0.7, '#2ecc71'],   # Grøn (god beholdning)
            [1.0, '#27ae60']    # Mørkegrøn (fuld)
        ],
        range_color=[0, 100],
        range_x=[0, 100],
        title='Spritbeholdning pr. hospital og lokale i %',
        labels={'beholdning': 'Beholdning i %', 'sted': 'Hospital / Lokale'},
        text='beholdning'
    )

    fig.update_traces(
        texttemplate='%{text}%',
        textposition='outside'
    )

    fig.update_layout(
        plot_bgcolor='#272b34',
        paper_bgcolor='#272b34',
        font_color='white',
        xaxis=dict(gridcolor='#444', dtick=20),
        yaxis=dict(gridcolor='#444'),
        coloraxis_colorbar=dict(
            title="Niveau (%)"
        )
    )

    graphJSON = fig.to_json()
    return render_template('bar.html', graphJSON=graphJSON)

if __name__ == '__main__':
    app.run(debug=True)